# Bank-data-etl-pipeline
End-to-end ETL project using Python. Extracts raw banking market-cap data from the web, transforms values into different currencies using FX rates, and loads the processed dataset into CSV and SQLite. Built with BeautifulSoup, pandas, and SQLAlchemy — with structured logging for monitoring.

## Tech Used
- Python
- Pandas
- BeautifulSoup
- SQLAlchemy (SQLite)
- Logging with rotation (TimedRotatingFileHandler)

## Features
✔ Web scraping -> extract table  
✔ Transform currency values (USD → EUR/GBP/INR)  
✔ Load to CSV and SQLite database  
✔ Logging with timestamp + log file rotation  
