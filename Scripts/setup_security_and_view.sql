-- Semantic view + read-only agent login.
-- Run with sqlcmd variables, e.g.:
--   sqlcmd ... -v DB=LogisticsDB AGENT_USER=USR_FDE_RO AGENT_PASSWORD="..." -i setup_security_and_view.sql
USE [$(DB)];
GO
IF SCHEMA_ID('FDE_VIEWS') IS NULL EXEC('CREATE SCHEMA FDE_VIEWS');
GO
CREATE OR ALTER VIEW FDE_VIEWS.VW_ACTIVE_FLEET AS
SELECT
    TS_UTC                       AS [Timestamp],
    V_LAT                        AS [Latitude],
    V_LON                        AS [Longitude],
    CAST(IOT_TEMP_VAL_C AS FLOAT) AS [Current_Temperature_C],
    CGO_COND_CD                  AS [Cargo_Condition_Code],
    RISK_CLS_TXT                 AS [Risk_Classification],
    DELAY_PROB_DEC               AS [Delay_Probability],
    PRT_CNG_LVL                  AS [Port_Congestion_Level],
    RT_RSK_IDX                   AS [Route_Risk_Index]
FROM dbo.TBL_SC_FLEET_HIST_RAW;
GO
USE master;
IF SUSER_ID('$(AGENT_USER)') IS NULL
    CREATE LOGIN [$(AGENT_USER)] WITH PASSWORD = '$(AGENT_PASSWORD)', DEFAULT_DATABASE = [$(DB)];
GO
USE [$(DB)];
IF USER_ID('$(AGENT_USER)') IS NULL
    CREATE USER [$(AGENT_USER)] FOR LOGIN [$(AGENT_USER)];
GRANT SELECT ON FDE_VIEWS.VW_ACTIVE_FLEET TO [$(AGENT_USER)];
DENY SELECT ON dbo.TBL_SC_FLEET_HIST_RAW TO [$(AGENT_USER)];
DENY INSERT, UPDATE, DELETE, ALTER ON SCHEMA::dbo TO [$(AGENT_USER)];
DENY INSERT, UPDATE, DELETE, ALTER ON SCHEMA::FDE_VIEWS TO [$(AGENT_USER)];
GO
