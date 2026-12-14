-- Semantic view + read-only agent principal + audit table.
-- Runs against the target database on local SQL Server and on Azure SQL Database,
-- so it has no USE statements (Azure SQL does not support them).
-- Applied by Scripts/apply_sql_setup.py, which fills in the $(DB), $(AGENT_USER) and
-- $(AGENT_PASSWORD) sqlcmd-style variables.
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
-- Agent principal. Azure SQL Database (EngineEdition 5) gets a contained user with a
-- password, because logins live in its master database, which this connection cannot USE.
-- SQL Server gets a server login plus a database user, as before.
IF CAST(SERVERPROPERTY('EngineEdition') AS INT) = 5
BEGIN
    IF USER_ID('$(AGENT_USER)') IS NULL
        EXEC('CREATE USER [$(AGENT_USER)] WITH PASSWORD = ''$(AGENT_PASSWORD)''');
END
ELSE
BEGIN
    IF SUSER_ID('$(AGENT_USER)') IS NULL
        EXEC('CREATE LOGIN [$(AGENT_USER)] WITH PASSWORD = ''$(AGENT_PASSWORD)'', DEFAULT_DATABASE = [$(DB)]');
    IF USER_ID('$(AGENT_USER)') IS NULL
        EXEC('CREATE USER [$(AGENT_USER)] FOR LOGIN [$(AGENT_USER)]');
END
GO
GRANT SELECT ON FDE_VIEWS.VW_ACTIVE_FLEET TO [$(AGENT_USER)];
DENY SELECT ON dbo.TBL_SC_FLEET_HIST_RAW TO [$(AGENT_USER)];
DENY INSERT, UPDATE, DELETE, ALTER ON SCHEMA::dbo TO [$(AGENT_USER)];
DENY INSERT, UPDATE, DELETE, ALTER ON SCHEMA::FDE_VIEWS TO [$(AGENT_USER)];
GO

-- Audit trail: the agent may append rows but never read, change or delete them.
-- Kept in its own schema because the DENY INSERT on FDE_VIEWS above would override a GRANT.
IF SCHEMA_ID('AUDIT') IS NULL EXEC('CREATE SCHEMA AUDIT');
GO
IF OBJECT_ID('AUDIT.AgentAuditLog') IS NULL
    CREATE TABLE AUDIT.AgentAuditLog (
        LogID        INT IDENTITY(1,1) PRIMARY KEY,
        [Timestamp]  DATETIME2     NOT NULL DEFAULT SYSUTCDATETIME(),
        SessionID    NVARCHAR(64)  NOT NULL,
        NodeExecuted NVARCHAR(64)  NOT NULL,
        ToolName     NVARCHAR(128) NULL,
        Content      NVARCHAR(MAX) NULL
    );
GRANT INSERT ON AUDIT.AgentAuditLog TO [$(AGENT_USER)];
DENY SELECT, UPDATE, DELETE, ALTER ON SCHEMA::AUDIT TO [$(AGENT_USER)];
GO
