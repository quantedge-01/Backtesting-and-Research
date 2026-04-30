import pandas as pd
from ta import momentum
import logging
from math import floor
import talib
import os
import numpy as np
import multiprocessing
from concurrent.futures import ProcessPoolExecutor
from termcolor import colored, cprint
from datetime import datetime, time, timedelta
from backtestTools.util import setup_logger
from stocktrends import indicators
from backtestTools.histData import getEquityBacktestData, getFnoBacktestData
from backtestTools.algoLogic import baseAlgoLogic, equityOverNightAlgoLogic
from backtestTools.histData import getEquityBacktestData, getFnoBacktestData    
from datetime import datetime     
import pandas as pd     
from stocktrends import LineBreak
import pandas_ta as ta

class algoLogic(baseAlgoLogic):
    def runBacktest(self, portfolio, startDate, endDate,don_period,line_break_period,macd_fast , macd_slow):
        cprint(
            f"Backtesting: {self.strategyName} UID: {self.fileDirUid}", "green")
        total_days = (endDate.date() - startDate.date()).days
        current_day = -1

        startTime = datetime.combine(startDate.date(), time(0, 0, 0))
        endTime = datetime.combine(endDate.date(), time(0, 0, 0))

        for batch in portfolio:
            processes = []
            for stock in batch:
                p = multiprocessing.Process(
                    target=self.backtest, args=(stock, startTime, endTime,don_period, line_break_period, macd_fast, macd_slow))
                
#                 p = multiprocessing.Process(
# +                    target=self.backtest,
# +                    args=(stock, startTime, endTime, don_period, line_break_period, macd_fast, macd_slow))
                
                p.start()
                processes.append(p)
            
            # Wait for all processes to finish
            for p in processes:
                p.join()

        return self.fileDir["backtestResultsStrategyUid"], self.combinePnlCsv()
    
    def getLineBreakData(self, df,line_break_period):
        df.reset_index( inplace=True)
        df = df.rename(columns={'o': 'open', 'h': 'high', 'l': 'low', 'c': 'close', 'ti':'date'})
        lineBreak = indicators.LineBreak(df)
        lineBreak.line_number = line_break_period
        # lineBreak.chart_type = indicators.LineBreak.PERIOD_CLOSE
        lineBreakData = lineBreak.get_ohlc_data()
        lineBreakData = lineBreakData.rename(columns={'open': 'o', 'high': 'h', 'low': 'l', 'close': 'c', 'date':'ti'})

        lineBreakData.set_index('ti', inplace=True)
        lineBreakData = (lineBreakData.reset_index().set_index('ti').sort_index())

        return lineBreakData
    
    def make_donchian_channel(self, data_df,don_period):
        don_df = ta.donchian(data_df['h'], data_df['l'], lower_length=don_period, upper_length=don_period)
        return don_df

    def backtest(self, stockName, startDate, endDate,don_period,line_break_period,macd_fast , macd_slow):

        # stockName = stock_pair[0]
        startTimeEpoch = startDate.timestamp()
        # print(startTimeEpoch)
        endTimeEpoch = endDate.timestamp()

        stockAlgoLogic = equityOverNightAlgoLogic(stockName, self.fileDir)
        stockAlgoLogic.humanTime = startDate

        # col = ["stoploss","type", 'primary']
        # stockAlgoLogic.addColumnsToOpenPnlDf(col)

        # primary_sym = stock_pair[0]
        # secondary_sym = stock_pair[1]

        primary_lot = 75
        secondary_lot = 100
    
        renko_log = f"{stockAlgoLogic.fileDir['backtestResultsStrategyLogs']}/{stockName}"
        if not os.path.exists(renko_log):
                os.makedirs(renko_log)
        try:
            tf = f"{time_frame}min"
            # print(tf)
            df_primary = getFnoBacktestData(stockName, startTimeEpoch - 25920000, endTimeEpoch,tf)
            # print(df_primary)
            # df_secondary = getFnoBacktestData(secondary_sym, startTimeEpoch - 25920000, endTimeEpoch, "60Min")
            # df_primary = getEquityBacktestData(stockName, startTimeEpoch - 25920000, endTimeEpoch, "15Min")
            # df_secondary = getEquityBacktestData(secondary_sym, startTimeEpoch - 25920000, endTimeEpoch, "60Min")
            # df = getEquityBacktestData(stockName, startTimeEpoch - 2592000, endTimeEpoch, "1Min")
        except Exception as e:
            raise Exception(e)
        
        df = df_primary.copy(deep = True)
        df = self.getLineBreakData(df,line_break_period)

        # don_df = self.make_donchian_channel(df)
        # df['DCL_50_50'] = don_df['DCL_50_50']
        # df['DCM_50_50'] = don_df['DCM_50_50']
        # df['DCU_50_50'] = don_df['DCU_50_50']
        # df['signal'] = np.where(df['c'] > df['DCM_50_50'], 1, -1)
    
        df["macd"], df["macdSignal"], df["macdHist"] = talib.MACD(df['c'], fastperiod=macd_fast, slowperiod=macd_slow, signalperiod=9)
        df.dropna(inplace  = True)

        df['Hist_Positive'] = df['macdHist'] > 0


        df = df[df.index >= startTimeEpoch]
        df.to_csv(
            f"{stockAlgoLogic.fileDir['backtestResultsCandleData']}{stockName}_{stockAlgoLogic.humanTime.date()}_df.csv")
        
        lastIndex = []
        trend_log_records = []
        df_index_list = list(df.index)
        
        primary_c_series = df['c']
        close_series = df['c']
        open_series = df['o']
        high_series = df['h']
        low_series = df['l']

        signal_series = df['Hist_Positive']

        margin =150000

        for timeData in df_primary.index:
            dt = datetime.fromtimestamp(timeData)
            run_times = 2 if dt.hour == 15 and dt.minute == 15 else 1
            
            for _ in range(run_times):
                min_1_ref = timeData - (60 * time_frame)
                if _ == 1: ### this also
                    min_1_ref = timeData # this also
                stockAlgoLogic.timeData = timeData
                stockAlgoLogic.humanTime = datetime.fromtimestamp(timeData)

                    # print(df_index_list)

                if min_1_ref in df_primary.index:

                    if min_1_ref in df_index_list:
                        # print('id',min_1_ref , 'mi' , df_index_list)
                        print(f"Processing {stockName} for time {stockAlgoLogic.humanTime}")
                        self.strategyLogger.info(f"Datetime: {stockAlgoLogic.humanTime} | Stock: {stockName} | Close: {close_series[min_1_ref]} | Open: {open_series[min_1_ref]}")
                    
                        lastIndex.append(min_1_ref)
                        if len(lastIndex) > 2:
                            lastIndex.pop(0)

                        if len(lastIndex) == 2 and lastIndex[0] != lastIndex[1]:
                            if not stockAlgoLogic.openPnl.empty:

                                for index, row in stockAlgoLogic.openPnl.iterrows():
                                    stockAlgoLogic.openPnl.at[index, 'CurrentPrice'] = primary_c_series[min_1_ref]
                                stockAlgoLogic.pnlCalculator()

                                total_pnl = stockAlgoLogic.openPnl['Pnl'].sum()

                                for index, row in stockAlgoLogic.openPnl.iterrows():
                                        
                                        # if (row['type'] and close_series[min_1_ref] < row['stoploss']) or \
                                        #     (not row['type'] and close_series[min_1_ref] > row['stoploss']):
                                        #     exit_price = row['CurrentPrice']
                                        #     exitType = 'SL'
                                        #     self.strategyLogger.info(row)
                                        #     stockAlgoLogic.exitOrder(index, exitType, exit_price)
                                        # else
                                        # if ((row['PositionStatus'] == 1 and not signal_series[min_1_ref] ) or \
                                        #     (row['PositionStatus'] == -1 and signal_series[min_1_ref])):
                                        #     exit_price = row['CurrentPrice']
                                        #     exitType = 'TARGET'
                                        #     # self.strategyLogger.info(row)
                                        #     stockAlgoLogic.exitOrder(index, exitType, exit_price)

                                    if ((row['PositionStatus'] == 1 and not signal_series[min_1_ref]) or
                                        (row['PositionStatus'] == -1 and signal_series[min_1_ref])):
                                        exit_price = row['CurrentPrice']
                                        exitType = 'TARGET'
                                        stockAlgoLogic.exitOrder(index, exitType, exit_price)

                            open_len = len(stockAlgoLogic.openPnl)
                            if open_len < 1:
                                if signal_series[min_1_ref]:
                                    stop_loss = low_series[min_1_ref]
                                    stockAlgoLogic.entryOrder(
                                        primary_c_series[min_1_ref], stockName,  primary_lot, "BUY")
                                    # stockAlgoLogic.entryOrder(
                                    #     secondary_c_series[min_1_ref], secondary_sym,  int(secondary_lot * close_series[min_1_ref]), "SELL", {'stoploss':stop_loss, 'type':True, 'primary':False})
                                    self.strategyLogger.info(stockAlgoLogic.openPnl)
                                elif not signal_series[min_1_ref]:
                                    stop_loss = high_series[min_1_ref]
                                    stockAlgoLogic.entryOrder(
                                        primary_c_series[min_1_ref], stockName,  primary_lot, "SELL")
                                        # stockAlgoLogic.entryOrder(
                                        #     secondary_c_series[min_1_ref], secondary_sym,  int(secondary_lot * close_series[min_1_ref]), "BUY", {'stoploss':stop_loss, 'type':False, 'primary':False})
                                    self.strategyLogger.info(stockAlgoLogic.openPnl)

# print(dailyReport.csv)

    def make_ohlc_ratio_df(self, df1, df2, lot_size_1, lot_size_2):
        """
        Returns a DataFrame with the same index as df1/df2 (must be identical),
        and columns 'o', 'h', 'l', 'c' as the ratio df1/df2 for each column.
        """
        # Ensure both dataframes have the same index
        common_index = df1.index.intersection(df2.index)
        df1 = df1.loc[common_index]
        df2 = df2.loc[common_index]

        ratio_df = pd.DataFrame(index=common_index)
        for col in ['o', 'h', 'l', 'c']:
            ratio_df[col] = (((df1[col]*lot_size_1) / (df2[col]*lot_size_2))).round(4)
        ratio_df['ti'] = ratio_df.index
        # ratio_df = ratio_df.set_index('ti')
        return ratio_df
    
    def getRenkoData(self, df, renkoSize):
        df.reset_index( inplace=True)
        df = df.rename(columns={'o': 'open', 'h': 'high', 'l': 'low', 'c': 'close', 'ti':'date'})
        renko = indicators.Renko(df)
        renko.brick_size = renkoSize
        renko.chart_type = indicators.Renko.PERIOD_CLOSE
        renkoData = renko.get_ohlc_data()
        renkoData = renkoData.rename(columns={'open': 'o', 'high': 'h', 'low': 'l', 'close': 'c', 'date':'ti'})
        renkoData.set_index('ti', inplace=True)
        renkoData = (renkoData.reset_index().drop_duplicates(subset='ti', keep='last').set_index('ti').sort_index())

        self.renkoSize = renkoSize

        return renkoData
    
    def getPnfData(self, df, renkoSize):
        df.reset_index( inplace=True)
        # Keep only the required columns before renaming
        df = df.rename(columns={'o': 'open', 'h': 'high', 'l': 'low', 'c': 'close', 'ti':'date'})
        
        pnf = indicators.PnF(df)
        pnf.box_size = renkoSize
        pnf.reversal_size = 2
        df.to_csv('temp_ratio_input_df.csv')
        pnfData = pnf.get_ohlc_data()
        pnfData = pnfData.rename(columns={'open': 'o', 'high': 'h', 'low': 'l', 'close': 'c', 'date':'ti'})
        pnfData.set_index('ti', inplace=True)
        pnfData.to_csv('micro_df.csv')
        pnfData = (pnfData.reset_index().drop_duplicates(subset='ti', keep='last').set_index('ti').sort_index())
        # Group consecutive uptrend (green) and downtrend (red) candles as single candles
        # Mark a new group whenever uptrend changes
        pnfData['group'] = (pnfData['uptrend'] != pnfData['uptrend'].shift()).cumsum()

        # Aggregate
        grouped = (
            pnfData
            .groupby('group', as_index=False)
            .agg(
                ti=('o', 'idxmin'),          # first index in group
                o=('o', 'first'),
                h=('h', 'max'),
                l=('l', 'min'),
                c=('c', 'last'),
                uptrend=('uptrend', 'first')
            )
        )

        # Make 'ti' the index
        grouped = grouped.set_index('ti')
        grouped.to_csv('micro_grouped_df.csv')
        return grouped


    def ema(self, series, length):
        return series.ewm(span=length, adjust=False).mean()

    def stc(self, df, fast_length=26, slow_length=50, cycle_length=12, smooth=0.5):
        # Step 1: MACD-like difference
        macd = self.ema(df['close'], fast_length) - self.ema(df['close'], slow_length)

        # Step 2: Normalize MACD to 0–100
        lowest_macd = macd.rolling(cycle_length).min()
        highest_macd = macd.rolling(cycle_length).max()
        stoch_macd = (macd - lowest_macd) / (highest_macd - lowest_macd) * 100

        # Step 3: Smooth once (EMA-style recursive)
        smoothed = stoch_macd.copy()
        for i in range(1, len(smoothed)):
            if pd.notna(smoothed.iloc[i]):
                smoothed.iloc[i] = smoothed.iloc[i-1] + smooth * (smoothed.iloc[i] - smoothed.iloc[i-1])

        # Step 4: Normalize again
        lowest = smoothed.rolling(cycle_length).min()
        highest = smoothed.rolling(cycle_length).max()
        stoch_smooth = (smoothed - lowest) / (highest - lowest) * 100

        # Step 5: Final smoothing
        stc_vals = stoch_smooth.copy()
        for i in range(1, len(stc_vals)):
            if pd.notna(stc_vals.iloc[i]):
                stc_vals.iloc[i] = stc_vals.iloc[i-1] + smooth * (stc_vals.iloc[i] - stc_vals.iloc[i-1])

        df['STC'] = stc_vals
        return df

    def calculate_heikin_ashi(df):
        df_ha = pd.DataFrame(index=df.index) # Create a new DataFrame for Heikin Ashi
        
        # Calculate HA Close
        df_ha['c'] = (df['o'] + df['h'] + df['l'] + df['c']) / 4
        
        # Calculate HA Open
        # For the first candle, HA Open is the average of the regular Open and Close
        df_ha['o'] = 0.0 # Initialize with a placeholder
        df_ha.iloc[0, df_ha.columns.get_loc('o')] = (df['o'].iloc[0] + df['c'].iloc[0]) / 2
        
        # For subsequent candles, HA Open is the average of the previous HA Open and HA Close
        for i in range(1, len(df)):
            df_ha.iloc[i, df_ha.columns.get_loc('o')] = (df_ha['o'].iloc[i-1] + df_ha['c'].iloc[i-1]) / 2

        # Calculate HA High
        df_ha['h'] = df[['h', 'o', 'c']].max(axis=1)

        # Calculate HA Low
        df_ha['l'] = df[['l', 'o', 'c']].min(axis=1)
        
        return df_ha
    
if __name__ == "__main__":
    from datetime import datetime, timedelta
    from backtestTools.util import createPortfolio, calculateDailyReport, limitCapital, generateReportFile

    startNow = datetime.now()
    
    don_period = 50
    line_break_period = 5
    time_frame = 60
    macd_fast = 100
    macd_slow = 200

    # Define Strategy Nomenclature
    devName = "KJ"
    # Change 'strategyName' from 'rsiDmiIntraday' to 'rsiDmiOvernight' to switch between strategy
    strategyName = f"lb_{line_break_period}"
    version = f"macd_{macd_slow,macd_fast}_tf{time_frame}"
   
    # Define Start date and End date
    startDate = datetime(2020, 1, 1, 0, 0)
    endDate = datetime(2025, 9, 30, 0, 0)
    # endDate = datetime.now()

    # portfolio = createPortfolio("stocks.md", 19)
    portfolio = [['NIFTY 50']]

    algoLogicObj = algoLogic(devName, strategyName, version)
    fileDir, closedPnl = algoLogicObj.runBacktest(
        portfolio, startDate, endDate,don_period,line_break_period,macd_fast , macd_slow)

    # Generate metric report based on backtest results
    # print("Starting post processing calculation...")

    dailyReport = calculateDailyReport(
        closedPnl, fileDir, timeFrame=timedelta(days=1), mtm=True, fno=False)

    generateReportFile(dailyReport, fileDir)

    endNow = datetime.now()
    print(f"Done. Ended in {endNow-startNow}")