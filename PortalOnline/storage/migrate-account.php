<?php
declare(strict_types=1);
if(PHP_SAPI!=='cli'){http_response_code(404);exit;}
require __DIR__.'/portal.php';
foreach(require __DIR__.'/account-schema.php' as $sql)db()->exec($sql);
// Existing installs have the original devices table. Only add the independent
// remote-dispatch pause column; never overwrite connection state.
if(!db()->query("SHOW COLUMNS FROM ph_devices LIKE 'paused'")->fetch())db()->exec("ALTER TABLE ph_devices ADD COLUMN paused TINYINT NOT NULL DEFAULT 0 AFTER revoked");
echo "Migração da Central por conta concluída.\n";
