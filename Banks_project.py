import logging
from logging.handlers import TimedRotatingFileHandler
from datetime import datetime
import requests
from bs4 import BeautifulSoup
from io import StringIO
import pandas as pd
from pathlib import Path
from sqlalchemy import create_engine , text

# Logging the timestamps
#Sorry went for a different and modern route
def log_progress(name="pipeline", log_dir="logs", level=logging.INFO, when = "midnight" , backup_count = 7):

    Path(log_dir).mkdir(exist_ok=True)
    logger = logging.getLogger(name)
    logger.setLevel(level) 

    if logger.hasHandlers():
        logger.handlers.clear()

    fmt = "%(asctime)s [%(levelname)s] (%(filename)s:%(lineno)d) - %(message)s"
    timefmt = "%d/%m/%y - %H:%M:%S"
    formatter = logging.Formatter(fmt, datefmt=timefmt)

    ch = logging.StreamHandler() 
    ch.setLevel(level)
    ch.setFormatter(formatter)
    logger.addHandler(ch)

    log_file = Path(log_dir) / f'{name}_{datetime.now().strftime("%Y%m%d_%H%M%S")}.log'
    fh = TimedRotatingFileHandler(filename=str(log_file), when=when, interval=1, backupCount= backup_count, encoding="utf-8")
    fh.setLevel(level)
    fh.setFormatter(formatter)
    logger.addHandler(fh)
    return logger


#Extraction process 
def extract (url : str, table_attr : int, logger= None) -> pd.DataFrame:
    if logger:
        logger.info(f"Extracting data from {url}")

    try:
        response = requests.get(url , timeout=10)
        response.raise_for_status()
        if logger:
            logger.info("Response raised succesfully")
    except requests.RequestException as e:
        if logger:
            logger.error(f"Error during HTTP request : {e}")
        raise

    soup = BeautifulSoup(response.text, "lxml")
    html_soup = str(soup)
    tables = pd.read_html(StringIO(html_soup),header=0)[0]
    tables.columns =[str(c).strip().replace("\n", " ") for c in tables.columns]
    if logger:
        logger.info(f"found {len(tables)} tables in the page")
    df_market_cap = tables

    df_market_cap =df_market_cap.rename(columns={"Market cap (US$ billion)": "MC_USD_Billion"})
    if logger:
        logger.info("Extraction completed succesfully")
    return df_market_cap 


#Reading from the given csv file
def read_from_csv(path:str, logger=None)-> dict:
    if logger:
        logger.info("Reading CSV file")
    fx = pd.read_csv(path)
    fx.columns = [c.strip().lower() for c in fx.columns]

    if 'currency' not in fx.columns or 'rate' not in fx.columns:
        raise ValueError("FX columns must contain currency and rates columns")
    
    fx['currency'] = fx['currency'].astype(str).str.strip().str.upper()
    fx['rate'] = pd.to_numeric(fx['rate'], errors='coerce')

    if fx["rate"].isna().any():
        raise ValueError("Some fx could not be parsed as number")
    
    rates = fx.set_index('currency')['rate'].to_dict()

    if logger:
        logger.info("Completed reading CSV file")
    return rates


#Transformation of data
def transform(df : pd.DataFrame, usd_col : str, rates: dict, logger = None)-> pd.DataFrame:
    
    if logger:
        logger.info("Transformation of data started")

    if usd_col not in df.columns:
        raise KeyError(f"{usd_col} could not be found in dataframe")
    
    df[usd_col] = pd.to_numeric(df[usd_col], errors='coerce')

    created_col = []

    for cur_raw, rate in rates.items():
        cur = str(cur_raw).strip().upper()
        if cur not in {'EUR', 'GBP', 'INR'}:
            continue

        try:
            r=float(rate)
        except Exception:
            raise ValueError("Rate is not numeric")
        if pd.isna(r) or r <=0:
            raise ValueError("Invalid rate")
    

        exc_rate = f"MC_{cur}_Billion"
        df[exc_rate] = df[usd_col] * r
        created_col.append(exc_rate)

    if created_col:
        df[created_col] = df[created_col].round(3)
    if logger:
        logger.info("Transformation of data Completed")

    return df

#Loading to csv
def load_to_csv(df: pd.DataFrame, output_file : str, logger = None)-> None:
    try:
        df.to_csv(output_file, index=False, encoding='utf-8')
        if logger:
            logger.info("File loded to csv file")
    except Exception as e:
        if logger:
            logger.info(f"Failed to load csv: {e}")


#Loading to database
def load_to_db(df: pd.DataFrame, table_name: str, connection_string : str, logger = None, if_exist:str="replace", chuncksize:int| None = None)-> None:
    engine = create_engine(connection_string)
    try:
        with engine.begin() as conn: 
            df.to_sql(name=table_name, con=conn, if_exists=if_exist, chunksize=chuncksize, index= False)
        if logger:
            logger.info("Data succesfully loaded to db")
    except Exception as e:
        if logger:
            logger.info(f"Error in loading: {e}")
        raise

    finally:
        try:
            engine.dispose()
        except Exception:
            if logger:
                logger.debug("Disposal of engine raised an Exception ")


#Running queries
def run_queries(query:str, connection_string:str, logger=None, as_df :bool= True):

    engine = create_engine(connection_string)
    print(f"Your query: {query}")
    try:
        with engine.begin() as conn:
            results = conn.execute(text(query))
            if as_df:
                df = pd.DataFrame(results.fetchall(), columns=results.keys())
                if logger:
                    logger.info("Query ran successfully")
                return df
            else:
                return results.fetchall()
            
    except Exception as e:
        if logger:
            logger.error(f"Error in query execution {e}")
        raise
    finally:
        engine.dispose()

#Setting up logger
try:
    logger = log_progress()
except ValueError as e:
    print(f"logger was not setup properly: {e}")

#Given Url
url  = 'https://web.archive.org/web/20230908091635/https://en.wikipedia.org/wiki/List_of_largest_banks'

#Extracting the data
market_cap  =extract(url, 0,logger=logger)

#Transforming the data
rates = read_from_csv('exchange_rate.csv')
df_market=transform(market_cap,"MC_USD_Billion", rates, logger=logger)

#Loading to csv
load_to_csv(df_market, 'BankTransformed.csv', logger=logger)

#Loading to dataBase
connection_string = "sqlite:///banks.db"
load_to_db(df_market, "Largest_banks", connection_string, logger=logger)

# Queries
query1 = "SELECT * FROM Largest_banks"
query2 = "SELECT AVG(MC_GBP_Billion) FROM Largest_banks"
query3 = 'SELECT "Bank name" from Largest_banks LIMIT 5'

df1 = run_queries(query1, connection_string, logger=logger)
print(df1)
df2 = run_queries(query2, connection_string, logger=logger)
print(df2)
df3 = run_queries(query3, connection_string, logger=logger)
print(df3)