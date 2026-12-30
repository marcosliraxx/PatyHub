<?php
declare(strict_types=1);
if(PHP_SAPI!=='cli'){http_response_code(404);exit;}
require __DIR__.'/portal.php';
foreach(require __DIR__.'/account-schema.php' as $sql)db()->exec($sql);
echo "Migração da Central por conta concluída.\n";
