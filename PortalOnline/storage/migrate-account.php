<?php
declare(strict_types=1);
if(PHP_SAPI!=='cli'){http_response_code(404);exit;}
require __DIR__.'/portal.php';
foreach(require __DIR__.'/account-schema.php' as $sql)db()->exec($sql);
// Existing installs have the original devices table. Only add the independent
// remote-dispatch pause column; never overwrite connection state.
if(!db()->query("SHOW COLUMNS FROM ph_devices LIKE 'paused'")->fetch())db()->exec("ALTER TABLE ph_devices ADD COLUMN paused TINYINT NOT NULL DEFAULT 0 AFTER revoked");
if(!db()->query("SHOW COLUMNS FROM ph_devices LIKE 'allow_chat'")->fetch())db()->exec("ALTER TABLE ph_devices ADD COLUMN allow_chat TINYINT NOT NULL DEFAULT 0 AFTER allow_computer");
if(!db()->query("SHOW COLUMNS FROM ph_devices LIKE 'client_version'")->fetch())db()->exec("ALTER TABLE ph_devices ADD COLUMN client_version VARCHAR(32) NOT NULL DEFAULT '' AFTER allow_chat");
$kind=db()->query("SHOW COLUMNS FROM ph_device_jobs LIKE 'kind'")->fetch();
if($kind && !str_contains($kind['Type'],"'work_control'"))db()->exec("ALTER TABLE ph_device_jobs MODIFY kind ENUM('mission','computer','chat','update','settings','control','work_control') NOT NULL");
if(!db()->query("SHOW COLUMNS FROM ph_devices LIKE 'allow_history'")->fetch())db()->exec("ALTER TABLE ph_devices ADD COLUMN allow_history TINYINT NOT NULL DEFAULT 0 AFTER allow_chat");
if(!db()->query("SHOW COLUMNS FROM ph_device_jobs LIKE 'chat_id'")->fetch())db()->exec("ALTER TABLE ph_device_jobs ADD COLUMN chat_id VARCHAR(32) NULL AFTER kind");
if(!db()->query("SHOW COLUMNS FROM ph_devices LIKE 'allow_update'")->fetch())db()->exec("ALTER TABLE ph_devices ADD COLUMN allow_update TINYINT NOT NULL DEFAULT 0 AFTER allow_history");
if(!db()->query("SHOW COLUMNS FROM ph_devices LIKE 'allow_settings'")->fetch())db()->exec("ALTER TABLE ph_devices ADD COLUMN allow_settings TINYINT NOT NULL DEFAULT 0 AFTER allow_update");
if(!db()->query("SHOW COLUMNS FROM ph_devices LIKE 'allow_task_control'")->fetch())db()->exec("ALTER TABLE ph_devices ADD COLUMN allow_task_control TINYINT NOT NULL DEFAULT 0 AFTER allow_settings");
if(!db()->query("SHOW COLUMNS FROM ph_devices LIKE 'task_control_revision'")->fetch())db()->exec("ALTER TABLE ph_devices ADD COLUMN task_control_revision CHAR(32) NOT NULL DEFAULT '' AFTER allow_task_control");
if(!db()->query("SHOW COLUMNS FROM ph_device_jobs LIKE 'evidence_json'")->fetch())db()->exec("ALTER TABLE ph_device_jobs ADD COLUMN evidence_json TEXT NULL AFTER error");
if(!db()->query("SHOW COLUMNS FROM ph_device_jobs LIKE 'job_hold'")->fetch())db()->exec("ALTER TABLE ph_device_jobs ADD COLUMN job_hold TINYINT NOT NULL DEFAULT 0 AFTER evidence_json");
echo "Migração da Central por conta concluída.\n";
