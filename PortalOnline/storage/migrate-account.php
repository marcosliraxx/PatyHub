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
if($kind && !str_contains($kind['Type'],"'settings'"))db()->exec("ALTER TABLE ph_device_jobs MODIFY kind ENUM('mission','computer','chat','update','settings') NOT NULL");
if(!db()->query("SHOW COLUMNS FROM ph_devices LIKE 'allow_history'")->fetch())db()->exec("ALTER TABLE ph_devices ADD COLUMN allow_history TINYINT NOT NULL DEFAULT 0 AFTER allow_chat");
if(!db()->query("SHOW COLUMNS FROM ph_device_jobs LIKE 'chat_id'")->fetch())db()->exec("ALTER TABLE ph_device_jobs ADD COLUMN chat_id VARCHAR(32) NULL AFTER kind");
if(!db()->query("SHOW COLUMNS FROM ph_devices LIKE 'allow_update'")->fetch())db()->exec("ALTER TABLE ph_devices ADD COLUMN allow_update TINYINT NOT NULL DEFAULT 0 AFTER allow_history");
if(!db()->query("SHOW COLUMNS FROM ph_devices LIKE 'allow_settings'")->fetch())db()->exec("ALTER TABLE ph_devices ADD COLUMN allow_settings TINYINT NOT NULL DEFAULT 0 AFTER allow_update");
echo "Migração da Central por conta concluída.\n";
