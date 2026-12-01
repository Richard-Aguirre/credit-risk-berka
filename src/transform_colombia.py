"""
read the Colombia Colombia loan portfolio from the raw schema, clean it and save it to the processed schema.
"""

import pandas as pd
from sqlalchemy import text
from src.load import get_engine

COLUMN_NAMES = {
    "tipo_entidad": "entity_type",
    "codigo_entidad": "entity_code",
    "nombreentidad": "entity_name",
    "fecha_corte": "cutoff_date",
    "unicap": "group_code",
    "descrip_uc": "group_name",
    "renglon": "product_code",
    "desc_renglon": "product_name",
    "_1_saldo_de_la_cartera_a": "total_balance",
    "_2_vigente": "current_balance",
    "_16_n_mero_de_clientes_mora": "clients_past_due",
    "_17_calificaci_n_de_riesgo": "risk_a_clients",
    "_18_calificaci_n_de_riesgo": "risk_a_balance",
    "_19_calificaci_n_de_riesgo": "risk_b_clients",
    "_20_calificaci_n_de_riesgo": "risk_b_balance",
    "_21_calificaci_n_de_riesgo": "risk_c_clients",
    "_22_calificaci_n_de_riesgo": "risk_c_balance",
    "_23_calificaci_n_de_riesgo": "risk_d_clients",
    "_24_calificaci_n_de_riesgo": "risk_d_balance",
    "_25_calificaci_n_de_riesgo": "risk_e_clients",
    "_26_calificaci_n_de_riesgo": "risk_e_balance"
}


CREDIT_TYPES = {
    "1": "consumer",
    "2": "consumer",
    "3": "consumer",
    "4": "consumer",
    "5": "consumer",
    "6": "consumer",
    "7": "microcredit",
    "8": "microcredit",
    "9": "housing",
    "10": "housing",
    "11": "housing",
    "12": "housing",
    "13": "housing",
    "14": "housing",
    "15": "housing",
    "16": "housing",
    "17": "housing",
    "18": "housing",
    "19": "commercial",
    "20": "commercial",
    "21": "commercial",
    "22": "commercial",
    "23": "commercial",
    "24": "commercial",
    "25": "commercial",
    "26": "commercial",
    "27": "commercial",
    "28": "commercial",
    "29": "consumer",
    "30": "consumer",
    "31": "housing",
    "32": "housing"
}


FINAL_COLUMNS = ['entity_type', 'entity_code', 'entity_name', 'cutoff_date',
       'credit_type', 'group_code', 'group_name',
       'total_balance', 'current_balance', 'past_due', 'npl_ratio', 'clients_past_due',
       'risk_a_clients', 'risk_a_balance', 'risk_b_clients', 'risk_b_balance',
       'risk_c_clients', 'risk_c_balance', 'risk_d_clients', 'risk_d_balance',
       'risk_e_clients', 'risk_e_balance']


BALANCE_COLUMNS = ["total_balance", "current_balance", "risk_a_balance", "risk_b_balance", "risk_c_balance", "risk_d_balance", "risk_e_balance"]


CLIENT_COLUMNS = ["clients_past_due", "risk_a_clients", "risk_b_clients", "risk_c_clients", "risk_d_clients", "risk_e_clients"]


def read_raw(engine):
    """
    Read the Colombia loan portfolio from the raw schema in Neon.
    """
    df_raw = pd.read_sql("SELECT * FROM raw.co_loan_portfolio", engine)
    return df_raw


def clean(df_raw):
    """
    Apply the cleaning rules from notebook 05 and return the clean table.
    """
    # Choose columns and set data types
    df_clean = df_raw[list(COLUMN_NAMES)].rename(columns=COLUMN_NAMES)    
    df_clean[BALANCE_COLUMNS] = df_clean[BALANCE_COLUMNS].astype(float)
    df_clean[CLIENT_COLUMNS] = df_clean[CLIENT_COLUMNS].astype(int)
    df_clean["cutoff_date"] = pd.to_datetime(df_clean["cutoff_date"])

    # Keep only group head rows (renglon 5) to avoid double counting
    df_clean = df_clean[df_clean["product_code"] == "5"]      

    # Classify each group by credit type
    df_clean["credit_type"] = df_clean["group_code"].map(CREDIT_TYPES)    

    # Calculate past-due balance and delinquency rate, dropping impossible values
    df_clean["past_due"] = df_clean["total_balance"] - df_clean["current_balance"]    
    df_clean = df_clean[df_clean["past_due"] >= -1]
    df_clean["past_due"] = df_clean["past_due"].clip(lower=0)
    df_clean = df_clean[df_clean["total_balance"] > 0]
    df_clean["npl_ratio"] = df_clean["past_due"] / df_clean["total_balance"]

    # Drop reporting errors (100% delinquency with no clients and no raw arrears)
    suspicious = df_clean[(df_clean["npl_ratio"] == 1) & (df_clean["clients_past_due"] == 0)]    
    arrears_columns = [c for c in df_raw if "vencida" in c]
    suspicious_arrears = df_raw.loc[suspicious.index, arrears_columns].astype(float).sum(axis=1)
    report_errors = suspicious[suspicious_arrears == 0]
    df_clean = df_clean.drop(report_errors.index)

    # Keep the final columns 
    df_clean = df_clean[FINAL_COLUMNS]                                     
    return df_clean


def save_processed(df_clean, engine):
    """
    Save the clean table to the processed schema and verify the row count.
    """
    # Create the processed schema if it does not exist
    with engine.begin() as conn:                                                      
        conn.execute(text("CREATE SCHEMA IF NOT EXISTS processed"))

    # Save df_clean to the processed schema
    df_clean.to_sql("co_loan_portfolio", engine, schema="processed", if_exists="replace", index=False, chunksize=10000)   

    # Check that Neon has the same rows as df_clean
    neon_rows = int(pd.read_sql("SELECT COUNT(*) FROM processed.co_loan_portfolio", engine).iloc[0, 0])    
    if neon_rows != len(df_clean):
        raise ValueError(f"Row count mismatch: Neon has {neon_rows} rows, df_clean has {len(df_clean)}")
    print(f"Saved {neon_rows} rows to processed.co_loan_portfolio")


def main():
    """
    Run the full Colombia process: read the raw data, clean it and save it to the processed schema.
    """
    engine = get_engine()
    df_raw = read_raw(engine)
    df_clean = clean(df_raw)
    save_processed(df_clean, engine)


if __name__ == "__main__":
    main()