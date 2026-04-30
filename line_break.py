from backtestTools.util import calculateDailyReport, limitCapital, generateReportFile
from backtestTools.algoLogic import optOverNightAlgoLogic
from backtestTools.histData import getFnoBacktestData,connectToMongo
import numpy as np
import talib as ta
import pandas_ta as taa
from backtestTools.expiry import getExpiryData
from datetime import datetime, time, timedelta


class algoLogic(optOverNightAlgoLogic):

    def run(self, startDate, endDate, baseSym, indexSym):

        conn = connectToMongo()
        col = ["Stoploss_Op", "target" , 'index_sl' , 'option_type'] # add required column to open df
        self.addColumnsToOpenPnlDf(col) 

        startEpoch = startDate.timestamp() #specify the timeframe of the backtest
        endEpoch = endDate.timestamp()

        # This is for bringing the required data for the backtest
        try:
            df = getFnoBacktestData(indexSym, startEpoch, endEpoch, "1Min",conn=conn)
            df_5min = getFnoBacktestData(indexSym ,startEpoch -886400 , endEpoch , '5Min', conn = conn)
        except Exception as e:
            self.strategyLogger.info(f"Data not found for {baseSym} in range {startDate} to {endDate}")

        # Dropping nan values from both the df before ploting the indicator
        df.dropna(inplace=True)
        df_5min.dropna(inplace = True)

        df_5min.rename({   
            'o' : 'open', 
            'h' : 'high',   
            'l' : 'low',   
            'c' : 'close'
        }, axis  =1 , inplace = True)

        df_5min['date'] = df_5min['datetime']

        short_period = 50
        long_period = 100
        signal_period = 9

        #  plotting the indicator
        df_5min['EMA_short'] = df_5min['close'].ewm(span=short_period, adjust=False).mean()
        df_5min['EMA_long'] = df_5min['close'].ewm(span=long_period, adjust=False).mean()
        df_5min['MACD'] = df_5min['EMA_short'] - df_5min['EMA_long']
        df_5min['Signal'] = df_5min['MACD'].ewm(span=signal_period, adjust=False).mean()

        # # Histogram
        df_5min['Hist'] = df_5min['MACD'] - df_5min['Signal']

        # # Optional: see positive/negative
        df_5min['Hist_Positive'] = df_5min['Hist'] > 0

        # Making data ready for backtest after cleaning and ploting
        df_5min = df_5min[df_5min.index > startEpoch]

        # storing candle data 
        df.to_csv(f"{self.fileDir['backtestResultsCandleData']}{indexName}_1Min.csv")
        df_5min.to_csv(f"{self.fileDir['backtestResultsCandleData']}{indexName}_5Min.csv")

        lastIndexTimeData = [0, 0] # for storing the previous values
        last5MinIndexTimeData = [0, 0] # same but for 5 mins

        lotSize = int(getExpiryData(self.timeData, baseSym, conn = conn)["LotSize"])

        nearest_expiry= None
        first_trade = None
        crossed_50 = False
        current_trading_day = None
        for timeData in df_5min.index:
            try:
                self.timeData = float(timeData)
                self.humanTime = datetime.fromtimestamp(timeData)

                if current_trading_day != self.humanTime.date():
                    # first_trade = None
                    # crossed_50 = False
                    current_trading_day = self.humanTime.date()
                    print(current_trading_day)

                    if nearest_expiry is None or current_trading_day >= datetime.strptime(nearest_expiry, '%d%b%y').date():
                        expiry_details = getExpiryData(timeData, baseSym, conn=conn)
                        current_expiry_dt = datetime.strptime(expiry_details['CurrentExpiry'], '%d%b%y').date()

                        if current_trading_day >= current_expiry_dt:
                            nearest_expiry = expiry_details['NextExpiry']
                        else:
                            nearest_expiry = expiry_details['CurrentExpiry']

                    expiryEpoch = datetime.strptime(nearest_expiry, '%d%b%y').replace(hour=15, minute=20).timestamp()

                if (self.humanTime.time() < time(9, 16)) | (self.humanTime.time() > time(15, 30)):
                    continue # mak

                # storing previous 2 values of 1 min index data
                lastIndexTimeData.pop(0)
                lastIndexTimeData.append(timeData-60)

                # doing this for 5(5*60 = 300) mins as well and recording only when the ts matches the 5 min candle
                if (timeData-300) in df_5min.index:
                    last5MinIndexTimeData.pop(0)
                    last5MinIndexTimeData.append(timeData-300)

                # this block is for signals time filtering
                if (self.humanTime.time() < time(9, 16)) | (self.humanTime.time() > time(15, 25)):
                    continue

                if (timeData-300) in df_5min.index:
                    self.strategyLogger.info(f"Datetime: {self.humanTime}\tClose: {df.at[lastIndexTimeData[1],'c']}\tHigh: {df.at[lastIndexTimeData[1],'h']}\tLow: {df.at[lastIndexTimeData[1],'l']}\trsi: {df_5min.at[last5MinIndexTimeData[1],'rsi']}")

                # Update price #########################################################################
                if not self.openPnl.empty:
                    for index, row in self.openPnl.iterrows():
                        try:
                            data = self.fetchAndCacheFnoHistData(row["Symbol"],lastIndexTimeData[1], conn = conn)
                            self.openPnl.at[index, "CurrentPrice"] = data["c"]
                        except Exception as e:
                            self.strategyLogger.info(e)

                self.pnlCalculator()

                if not self.openPnl.empty:
                    for index, row in self.openPnl.iterrows():
                        symSide = row["Symbol"]
                        symSide = symSide[len(symSide) - 2:]
                        self.openPnl.at[index , 'option_type'] = symSide

                        # if row["CurrentPrice"] <= row["Target"]:
                        #     exitType = "Target Hit"
                        #     self.exitOrder(index, exitType, row["CurrentPrice"])

                        # elif row["CurrentPrice"] >= row["Stoploss"]:
                        #     exitType = "Stoploss Hit"
                        #     self.exitOrder(index, exitType, row["CurrentPrice"])

                        # elif self.timeData >= row["Expiry"]:
                        #     exitType =  "Expiry day Exit"
                        #     self.exitOrder(index, exitType,row["CurrentPrice"])

                        # elif symSide == 'CE' and df_5min.at[last5MinIndexTimeData[1], 'c'] >  row['index_sl']:
                        #     exitType = "Index sl hit ce_side"
                        #     self.exitOrder(index, exitType,row["CurrentPrice"])

                        # elif symSide == 'PE' and df_5min.at[last5MinIndexTimeData[1], 'c'] <  row['index_sl']:
                        #     exitType = "Index sl hit pe side"
                        #     self.exitOrder(index, exitType,row["CurrentPrice"])

                # Entry Conditions
                # this condition checks if current ts in 5 min df and ensures trade
                # print(df_5min.at[last5MinIndexTimeData[1], 'rsi'], 'rsiiiii')

                if ((timeData-300) in df_5min.index):
                    macd_signal = df_5min.at[last5MinIndexTimeData[1], 'rsi']

                    trade_signal, first_trade, crossed_50 = rsi_signal_logic(rsi_value, first_trade, crossed_50)

                    if trade_signal is not None:

                        if trade_signal == 'CE' and len(self.openPnl[self.openPnl['option_type'] == 'CE']) <= 3:
                            callSym = self.getCallSym(self.timeData, baseSym, df_5min.at[last5MinIndexTimeData[1], 'c'],expiry= nearest_expiry,conn = conn)

                            try:
                                data = self.fetchAndCacheFnoHistData(callSym, lastIndexTimeData[1], conn = conn)
                            except Exception as e:
                                self.strategyLogger.info(e)

                            target = 0.7 * data["c"]
                            stoploss = 1.3 * data["c"]

                            if last5MinIndexTimeData[0] == 0:
                                index_sl = df_5min.at[last5MinIndexTimeData[1], 'h']
                            else:
                                t_1_value, t_2_value = df_5min.at[last5MinIndexTimeData[1], 'h'] , df_5min.at[last5MinIndexTimeData[0], 'h']
                                index_sl = max(t_1_value , t_2_value)

                            self.entryOrder(data["c"], callSym, lotSize, "SELL", {
                        "Target": target,"Stoploss": stoploss,"Expiry": expiryEpoch,'index_sl':index_sl })

                        if trade_signal == 'PE' and  len(self.openPnl[self.openPnl['option_type'] == 'PE']) <= 3:
                            putSym = self.getPutSym(self.timeData, baseSym, df_5min.at[last5MinIndexTimeData[1], 'c'],expiry= nearest_expiry,conn = conn)
                            try:
                                data = self.fetchAndCacheFnoHistData(putSym, lastIndexTimeData[1],conn = conn)
                            except Exception as e:
                                self.strategyLogger.info(e)

                            target = 0.7 * data["c"]
                            stoploss = 1.3 * data["c"]

                            if last5MinIndexTimeData[0] == 0:
                                index_sl = df_5min.at[last5MinIndexTimeData[1], 'l']
                            else:
                                t_1_value, t_2_value = df_5min.at[last5MinIndexTimeData[1], 'l'] , df_5min.at[last5MinIndexTimeData[0], 'l']
                                index_sl = min(t_1_value , t_2_value)

                            self.entryOrder(data["c"], putSym, lotSize, "SELL", {
                        "Target": target,"Stoploss": stoploss,"Expiry": expiryEpoch, 'index_sl' : index_sl})

            except Exception as e:
                self.strategyLogger.info(f'encountered problem in {timeData} due to {e}')

        self.pnlCalculator()
        self.combinePnlCsv()

        return self.closedPnl, self.fileDir["backtestResultsStrategyUid"]
            

if __name__ == "__main__":
    startTime = datetime.now()

    devName = "karan"
    strategyName = "line_break"
    version = "1"

    startDate = datetime(2023, 8, 1, 9, 15)
    endDate = datetime(2025, 10,1, 15, 30)

    algo = algoLogic(devName, strategyName, version)

    baseSym = "NIFTY"
    indexName = "NIFTY 50"

    closedPnl, fileDir = algo.run(startDate, endDate, baseSym, indexName)

    endTime = datetime.now()
    print(f" Backtesting Done. Ended in {endTime-startTime}")

    print("Calculating Daily Pnl")
    dr = calculateDailyReport(closedPnl, fileDir, timeFrame=timedelta(minutes=5), mtm=True)

    limitCapital(closedPnl, fileDir, maxCapitalAmount=10000)
    generateReportFile(dr, fileDir)

    endTime = datetime.now()
    print(f"Done. Ended in {endTime-startTime}")