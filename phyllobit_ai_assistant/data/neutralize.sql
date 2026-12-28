-- A neutralized copy (development, tests) must not use the key of the production
-- database: each question would cost money.
DELETE FROM ir_config_parameter
 WHERE key = 'phyllobit_ai_assistant.api_key';
