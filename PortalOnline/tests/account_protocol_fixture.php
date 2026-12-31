<?php
declare(strict_types=1);
/**
 * Local, deterministic protocol fixture. Runs the actual account-devices.php
 * with an in-memory SQL double. No production DB, network, customer data or
 * credentials; not a replacement for actual InnoDB/concurrent HTTP tests.
 * Usage: php account_protocol_fixture.php [path/to/account-devices.php]
 */
final class Redirected extends RuntimeException {}
final class Result {
    public function __construct(private mixed $value=false){}
    public function rowCount():int{return (int)$this->value;}
    public function fetchAll(): array {return is_array($this->value)?$this->value:[];}
    public function fetch(): mixed {return $this->value;}
    public function fetchColumn(): mixed {return $this->value;}
}
final class FixtureDb {
    public array $users=[], $codes=[], $devices=[], $jobs=[], $grants=[], $chats=[], $messages=[], $work=[], $power=[], $powerRequests=[], $plans=[1=>1,2=>1];
    private ?array $backup=null;
    public int $last=0;
    public function beginTransaction(): bool {
        if ($this->backup!==null) throw new LogicException('nested transaction');
        $this->backup=[$this->users,$this->codes,$this->devices,$this->jobs,$this->last,$this->grants,$this->plans,$this->chats,$this->messages,$this->work,$this->power,$this->powerRequests];
        return true;
    }
    public function commit(): bool {$this->backup=null;return true;}
    public function rollBack(): bool {
        if($this->backup===null)throw new LogicException('no transaction');
        [$this->users,$this->codes,$this->devices,$this->jobs,$this->last,$this->grants,$this->plans,$this->chats,$this->messages,$this->work,$this->power,$this->powerRequests]=$this->backup;
        $this->backup=null;return true;
    }
    public function lastInsertId(): string {return (string)$this->last;}
    public function selectDevices(callable $condition): array {
        return array_values(array_filter($this->devices,$condition));
    }
}
$fake = new FixtureDb();
function db(): FixtureDb {global $fake;return $fake;}
function q(string $sql,array $p=[]): Result {
    $d=db();$s=strtolower(str_replace(["'","\"", " for update"],["","",""],$sql));
    // Strip lock syntax only to dispatch fixture operations. Actual source
    // retains locking; this fixture does not model MySQL locking semantics.
    $s=str_replace(' for update','',$s);
    if(str_starts_with($s,'select revision,busy,updated from ph_device_power'))return new Result($d->power[implode(':',$p)]??false);
    if(str_starts_with($s,'insert into ph_device_power (')){
        [$id,$gen,$rev,$busy,$updated]=$p;$d->power[$id.':'.$gen]=['revision'=>$rev,'busy'=>$busy,'updated'=>$updated];return new Result;
    }
    if(str_starts_with($s,'delete from ph_device_power where device_id=')){unset($d->power[implode(':',$p)]);return new Result;}
    if(str_starts_with($s,'update ph_device_power_requests set status=cancelled')){
        foreach($d->powerRequests as &$j)if($j['device_id']===(int)$p[0]&&$j['generation']===$p[1]&&$j['status']==='pending')$j['status']='cancelled';unset($j);return new Result;
    }
    if(str_starts_with($s,'update ph_device_power_requests set status=expired')){
        foreach($d->powerRequests as &$j)if($j['device_id']===(int)$p[0]&&$j['generation']===$p[1]&&in_array($j['status'],['pending','sent'],true)&&$j['expires']<=$p[2])$j['status']='expired';unset($j);return new Result;
    }
    if(str_starts_with($s,'select operation,revision from ph_device_power_requests')){
        $j=$d->powerRequests[$p[0]]??null;return new Result($j&&$j['device_id']===(int)$p[1]&&$j['generation']===$p[2]?$j:false);
    }
    if(str_starts_with($s,'select id from ph_device_power_requests')){
        foreach($d->powerRequests as $j)if($j['device_id']===(int)$p[0]&&$j['generation']===$p[1]&&(in_array($j['status'],['pending','sent'],true)||($j['status']==='accepted'&&$j['expires']>$p[2])))return new Result($j);return new Result(false);
    }
    if(str_starts_with($s,'select id from ph_device_jobs where device_id=? and generation=? and delivery in (pending,sent) limit 1')){
        foreach($d->jobs as $j)if($j['device_id']===(int)$p[0]&&$j['generation']===$p[1]&&in_array($j['delivery'],['pending','sent'],true))return new Result($j);return new Result(false);
    }
    if(str_starts_with($s,'insert into ph_device_power_requests')){
        [$jid,$id,$gen,$rev,$op,$created,$expires]=$p;$d->powerRequests[$jid]=['id'=>$jid,'device_id'=>(int)$id,'generation'=>$gen,'revision'=>$rev,'operation'=>$op,'status'=>'pending','message'=>'','created'=>$created,'expires'=>$expires];return new Result;
    }
    if(str_starts_with($s,'select id,revision,operation,expires from ph_device_power_requests')){
        foreach($d->powerRequests as $j)if($j['device_id']===(int)$p[0]&&$j['generation']===$p[1]&&$j['status']==='pending')return new Result($j);return new Result(false);
    }
    if(str_starts_with($s,'update ph_device_power_requests set status=sent')){
        $j=&$d->powerRequests[$p[0]];if($j['device_id']===(int)$p[1]&&$j['generation']===$p[2]&&$j['status']==='pending')$j['status']='sent';return new Result;
    }
    if(str_starts_with($s,'update ph_device_power_requests set status=?,message=?')){
        $j=&$d->powerRequests[$p[2]];if($j&&$j['device_id']===(int)$p[3]&&$j['generation']===$p[4]&&$j['status']==='sent'){$j['status']=$p[0];$j['message']=$p[1];}return new Result;
    }
    if(str_starts_with($s,'select revision,digest,allow_control,payload,updated from ph_device_work'))return new Result($d->work[implode(':',$p)]??false);
    if(str_starts_with($s,'delete from ph_device_work where device_id=?')){foreach($d->work as $k=>$row)if($row['device_id']===(int)$p[0])unset($d->work[$k]);return new Result;}
    if(str_starts_with($s,'insert into ph_device_work')){[$id,$gen,$rev,$digest,$control,$payload,$updated]=$p;$d->work[$id.':'.$gen]=['device_id'=>(int)$id,'generation'=>$gen,'revision'=>$rev,'digest'=>$digest,'allow_control'=>$control,'payload'=>$payload,'updated'=>$updated];return new Result;}
    if(str_starts_with($s,'update ph_device_work set updated=?')){[$stamp,$id,$gen,$rev,$digest]=$p;$key=$id.':'.$gen;if(isset($d->work[$key])&&$d->work[$key]['revision']===$rev&&$d->work[$key]['digest']===$digest)$d->work[$key]['updated']=$stamp;return new Result;}
    if(str_starts_with($s,'select id,delivery,message,created from ph_device_jobs where device_id=?'))return new Result(false);
    if(str_starts_with($s,'update ph_device_jobs set delivery=rejected,message=compartilhamento de trabalho revogado')||str_starts_with($s,'update ph_device_jobs set delivery=rejected,message=autorização de trabalho mudou')){
      foreach($d->jobs as &$j)if($j['device_id']===(int)$p[0]&&$j['generation']===$p[1]&&$j['kind']==='work_control'&&in_array($j['delivery'],['pending','sent'],true))$j['delivery']='rejected';unset($j);return new Result;
    }
    if(str_starts_with($s,'select active from ph_plans where id=?'))return new Result($d->plans[(int)$p[0]]??false);
    if(str_starts_with($s,'select password_hash from ph_users where id=?'))return new Result($d->users[(int)$p[0]]['password_hash']??false);
    if(str_starts_with($s,'select * from ph_device_authorizations where request_id=?'))return new Result($d->grants[$p[0]]??false);
    if(str_starts_with($s,'select * from ph_device_authorizations where device_code_hash=?')){
        foreach($d->grants as $r)if(hash_equals($r['device_code_hash'],$p[0]))return new Result($r);
        return new Result;
    }
    if(str_starts_with($s,'delete from ph_device_authorizations where expires<?')){
        foreach($d->grants as $id=>$r)if($r['expires']<$p[0])unset($d->grants[$id]);
        return new Result;
    }
    if(str_starts_with($s,'insert into ph_device_authorizations')){
        [$id,$code,$email,$name,$challenge,$expires]=$p;
        $d->grants[$id]=['request_id'=>$id,'device_code_hash'=>$code,'expected_email'=>$email,'device_name'=>$name,
            'code_challenge'=>$challenge,'expires'=>$expires,'last_poll'=>0,'status'=>'pending','approved_user'=>null,'auth_version'=>null,'device_id'=>null];
        return new Result;
    }
    if(str_starts_with($s,'update ph_device_authorizations set status=?')){
        [$status,$uid,$version,$id]=$p;$d->grants[$id]=array_replace($d->grants[$id],['status'=>$status,'approved_user'=>$uid,'auth_version'=>$version]);return new Result;
    }
    if(str_starts_with($s,'update ph_device_authorizations set last_poll=?')){
        $d->grants[$p[1]]['last_poll']=$p[0];return new Result;
    }
    if(str_starts_with($s,'update ph_device_authorizations set device_id=?')){
        $d->grants[$p[1]]['device_id']=$p[0];return new Result;
    }
    if(str_starts_with($s,'update ph_devices set paused=?')){
        $d->devices[(int)$p[1]]['paused']=$p[0];return new Result;
    }
    if(str_contains($s,'select ') && str_contains($s,' from ph_users where id=?')){
        return new Result($d->users[(int)$p[0]]??false);
    }
    if(str_starts_with($s,'select user_id from ph_activation_codes where code_hash=?')){
        return new Result($d->codes[$p[0]]??false);
    }
    if(str_starts_with($s,'select * from ph_activation_codes where code_hash=? and user_id=?')){
        $r=$d->codes[$p[0]]??null;return new Result($r&&$r['user_id']==(int)$p[1]?$r:false);
    }
    if(str_starts_with($s,'delete from ph_activation_codes where expires<? or')){
        foreach($d->codes as $k=>$r)if($r['expires']<$p[0]||($r['user_id']==$p[1]&&!$r['device_id']))unset($d->codes[$k]);
        return new Result;
    }
    if(str_starts_with($s,'insert into ph_activation_codes')){
        $d->codes[$p[0]]=['code_hash'=>$p[0],'user_id'=>(int)$p[1],'expires'=>$p[2],'device_id'=>null];
        return new Result;
    }
    if(str_starts_with($s,'update ph_activation_codes set device_id=?')){
        $d->codes[$p[1]]['device_id']=(int)$p[0];return new Result;
    }
    if(str_starts_with($s,'select count(*) from ph_devices where user_id=? and revoked=0')){
        return new Result(count($d->selectDevices(fn($r)=>$r['user_id']==(int)$p[0]&&!$r['revoked'])));
    }
    if(str_starts_with($s,'select ')&&str_contains($s,' from ph_devices where token_hash=?')){
        $matches=$d->selectDevices(fn($r)=>hash_equals($r['token_hash'],$p[0]));
        return new Result($matches[0]??false);
    }
    if(str_starts_with($s,'select ')&&str_contains($s,' from ph_devices where id=? and user_id=?')){
        $r=$d->devices[(int)$p[0]]??null;return new Result($r&&$r['user_id']==(int)$p[1]?$r:false);
    }
    if(str_starts_with($s,'select * from ph_devices where id=? and token_hash=?')){
        $r=$d->devices[(int)$p[0]]??null;return new Result($r&&hash_equals($r['token_hash'],$p[1])?$r:false);
    }
    if(str_starts_with($s,'insert into ph_devices')){
        $id=++$d->last;
        $d->devices[$id]=['id'=>$id,'user_id'=>(int)$p[0],'name'=>$p[1],'token_hash'=>$p[2],'generation'=>$p[3],
            'active'=>0,'revoked'=>0,'paused'=>0,'last_seen'=>0,'allow_mission'=>0,'allow_computer'=>0,'allow_chat'=>0,'allow_history'=>0,'allow_update'=>0,'allow_settings'=>0,'allow_task_control'=>0,'task_control_revision'=>'','client_version'=>''];
        return new Result;
    }
    if(str_starts_with($s,'update ph_devices set active=0')){
        $id=(int)$p[0];$v=['active'=>0,'last_seen'=>0,'allow_mission'=>0,'allow_computer'=>0,'allow_chat'=>0,'allow_history'=>0,'allow_update'=>0,'allow_settings'=>0,'allow_task_control'=>0,'task_control_revision'=>'','client_version'=>'','generation'=>''];
        if(str_contains($s,'revoked=1'))$v['revoked']=1;
        $d->devices[$id]=array_replace($d->devices[$id],$v);return new Result;
    }
    if(str_starts_with($s,'update ph_devices set generation=?,active=1')){
        $id=(int)$p[2];$d->devices[$id]=array_replace($d->devices[$id],['generation'=>$p[0],'active'=>1,'last_seen'=>$p[1],'allow_mission'=>0,'allow_computer'=>0,'allow_chat'=>0,'allow_history'=>0,'allow_update'=>0,'allow_settings'=>0,'allow_task_control'=>0,'task_control_revision'=>'','client_version'=>'']);return new Result;
    }
    if(str_starts_with($s,'update ph_devices set last_seen=?')){
        $id=(int)$p[5];$d->devices[$id]=array_replace($d->devices[$id],['last_seen'=>$p[0],'allow_mission'=>$p[1],'allow_computer'=>$p[2],'allow_chat'=>$p[3],'client_version'=>$p[4]]);return new Result;
    }
    if(str_starts_with($s,'update ph_devices set allow_task_control=0,task_control_revision=')&&str_contains($s,'where user_id=?')){
        foreach($d->devices as &$row)if($row['user_id']===(int)$p[0]){$row['allow_task_control']=0;$row['task_control_revision']='';}unset($row);return new Result;
    }
    if(str_starts_with($s,'select id from ph_devices where user_id=?'))return new Result($d->selectDevices(fn($row)=>$row['user_id']===(int)$p[0]));
    if(str_starts_with($s,'update ph_devices set allow_task_control=?')){$d->devices[(int)$p[2]]['allow_task_control']=$p[0];$d->devices[(int)$p[2]]['task_control_revision']=$p[1];return new Result;}
    if(str_starts_with($s,'update ph_device_jobs set delivery=rejected,message=controle revogado')){
        foreach($d->jobs as &$j)if($j['device_id']==(int)$p[0]&&$j['generation']===$p[1]&&$j['kind']==='control'&&in_array($j['delivery'],['pending','sent'],true))$j['delivery']='rejected';unset($j);return new Result;
    }
    if(str_starts_with($s,'update ph_device_jobs set evidence_json=?')){
        [$json,$hold,$id,$device,$gen]=$p;$j=$d->jobs[$id]??null;
        if($j&&$j['device_id']==(int)$device&&$j['generation']===$gen&&in_array($j['kind'],['mission','computer'],true)&&$j['delivery']==='accepted'){$d->jobs[$id]['evidence_json']=$json;$d->jobs[$id]['job_hold']=$hold;}
        return new Result;
    }
    if(str_starts_with($s,'update ph_device_jobs set message=? where id=?')){
        [$message,$id,$device,$gen]=$p;$j=$d->jobs[$id]??null;
        if($j&&$j['device_id']==(int)$device&&$j['generation']===$gen&&in_array($j['kind'],['mission','computer'],true)&&$j['delivery']==='accepted')$d->jobs[$id]['message']=$message;
        return new Result;
    }
    if(str_starts_with($s,'update ph_devices set allow_settings=?')){$d->devices[(int)$p[1]]['allow_settings']=$p[0];return new Result;}
    if(str_starts_with($s,'update ph_devices set allow_update=?')){$d->devices[(int)$p[1]]['allow_update']=$p[0];return new Result;}
    if(str_starts_with($s,'update ph_devices set name=?')){
        $d->devices[(int)$p[1]]['name']=$p[0];return new Result;
    }
    if(str_starts_with($s,'select ')&&str_contains($s,'from ph_device_jobs where id=? and device_id=?')){
        $r=$d->jobs[$p[0]]??null;
        if(str_starts_with($s,'select objective from ph_device_jobs')&&str_contains($s,'kind=control'))return new Result($r&&$r['device_id']==(int)$p[1]&&$r['generation']===$p[2]&&$r['kind']==='control'&&in_array($r['delivery'],['sent','expired'],true)?['objective'=>$r['objective']]:false);
        if(str_starts_with($s,'select id,kind,delivery,job_status,job_hold'))return new Result($r&&$r['device_id']==(int)$p[1]&&$r['generation']===$p[2]&&in_array($r['kind'],['mission','computer'],true)?$r:false);
        if(str_starts_with($s,'select chat_id '))return new Result($r&&$r['device_id']==(int)$p[1]&&$r['generation']===$p[2]?($r['chat_id']??false):false);return new Result($r&&$r['device_id']==(int)$p[1]?$r:false);
    }
    if(str_starts_with($s,'select id,delivery,job_status from ph_device_jobs where device_id=?')){ $r=array_values(array_filter($d->jobs,fn($j)=>$j['device_id']===(int)$p[0]&&$j['generation']===$p[1]&&$j['kind']==='update'&&in_array($j['delivery'],['pending','sent','accepted'],true)&&!acc_update_terminal($j)));usort($r,fn($a,$b)=>[$b['created'],$b['id']]<=>[$a['created'],$a['id']]);return new Result($r[0]??false); }
    if(str_starts_with($s,'update ph_device_jobs set delivery=cancelled,message=atualização cancelada')){ $j=$d->jobs[$p[0]]??null;if($j&&$j['device_id']===(int)$p[1]&&$j['generation']===$p[2]&&$j['kind']==='update'&&$j['delivery']==='pending'){$d->jobs[$p[0]]['delivery']='cancelled';return new Result(1);}return new Result(0); }
    if(str_starts_with($s,'update ph_device_jobs set delivery=cancelled,message=envio cancelado')){ $j=$d->jobs[$p[0]]??null;if($j&&$j['device_id']===(int)$p[1]&&in_array($j['kind'],['mission','computer','chat'],true)&&$j['delivery']==='pending'){$d->jobs[$p[0]]['delivery']='cancelled';return new Result(1);}return new Result(0); }
    if(str_starts_with($s,'update ph_device_jobs set delivery=cancelled')){
        foreach($d->jobs as &$j)if($j['device_id']==(int)$p[0]&&in_array($j['delivery'],['pending','sent'],true))$j['delivery']='cancelled';
        unset($j);return new Result;
    }
    if(str_starts_with($s,'update ph_device_jobs set delivery=expired')){
        foreach($d->jobs as &$j)if($j['device_id']==(int)$p[0]&&in_array($j['delivery'],['pending','sent'],true)&&$j['created']<$p[1])$j['delivery']='expired';
        unset($j);return new Result;
    }
    if(str_starts_with($s,'select count(*) from ph_device_jobs')){
        return new Result(count(array_filter($d->jobs,fn($j)=>$j['device_id']==(int)$p[0]&&in_array($j['delivery'],['pending','sent'],true))));
    }
    if(str_starts_with($s,'insert into ph_device_jobs')){
        if(isset($d->jobs[$p[0]]))throw new RuntimeException('duplicate id');
        [$id,$device,$gen,$kind,$objective,$created]=$p;
        $d->jobs[$id]=['id'=>$id,'device_id'=>(int)$device,'generation'=>$gen,'kind'=>$kind,'chat_id'=>$p[6]??null,'objective'=>$objective,'created'=>$created,'sent'=>0,'delivery'=>'pending','message'=>'','job_status'=>'','progress'=>'','result'=>'','error'=>''];
        return new Result;
    }
    if(str_starts_with($s,'update ph_devices set allow_history=?')){$d->devices[(int)$p[1]]['allow_history']=$p[0];return new Result;}
    if(str_starts_with($s,'insert into ph_device_chats')){$d->chats[implode(':',array_slice($p,0,3))]=array_combine(['device_id','generation','chat_id','title','updated_at','status','total'],$p);return new Result;}
    if(str_starts_with($s,'insert into ph_device_chat_messages')){$d->messages[implode(':',array_slice($p,0,4))]=array_combine(['device_id','generation','chat_id','position','id','role','text','time','provider','model'],$p);return new Result;}
    if(str_starts_with($s,'select chat_id from ph_device_chats')||str_starts_with($s,'select total from ph_device_chats')){
       if(count($p)===3){$c=$d->chats[implode(':',$p)]??null;return new Result(!$c?false:(str_starts_with($s,'select total')?$c['total']:$c['chat_id']));}
       return new Result(array_values(array_filter($d->chats,fn($c)=>$c['device_id']===$p[0]&&$c['generation']===$p[1])));
    }
    if(str_starts_with($s,'delete from ph_device_settings_uploads')||str_starts_with($s,'delete from ph_device_settings'))return new Result;
    if(str_starts_with($s,'delete from ph_device_jobs where device_id')&&str_contains($s,'kind=settings'))return new Result;
    if(str_starts_with($s,'delete from ph_device_chat_messages')||str_starts_with($s,'delete from ph_device_chats')){
       $k=str_contains($s,'messages')?'messages':'chats';foreach($d->$k as $key=>$v)if($v['device_id']===$p[0]&&(count($p)<2||$v['generation']===$p[1])&&(count($p)<3||$v['chat_id']===$p[2])&&(count($p)<4||$v['position']>=$p[3]))unset($d->{$k}[$key]);return new Result;
    }
    if(str_starts_with($s,'delete from ph_device_jobs where device_id')&&(str_contains($s,'chat_id is not null')||str_contains($s,'chat_id=?'))){foreach($d->jobs as $key=>$v)if($v['device_id']===$p[0]&&$v['kind']==='chat'&&isset($v['chat_id'])&&(count($p)<3||($v['generation']===$p[1]&&$v['chat_id']===$p[2])))unset($d->jobs[$key]);return new Result;}
    if(str_starts_with($s,'update ph_device_jobs set chat_id=?')){if(isset($d->jobs[$p[1]])&&$d->jobs[$p[1]]['device_id']===$p[2]&&$d->jobs[$p[1]]['generation']===$p[3]&&isset($d->jobs[$p[1]]['chat_id'])&&in_array($d->jobs[$p[1]]['chat_id'],['',$p[4]],true))$d->jobs[$p[1]]['chat_id']=$p[0];return new Result;}

    if(str_starts_with($s,'delete from ph_device_jobs where device_id')){
        foreach($d->jobs as $id=>$j)if($j['device_id']==(int)$p[0]&&$j['created']<$p[1])unset($d->jobs[$id]);
        return new Result;
    }
    if(str_starts_with($s,"update ph_device_jobs set delivery=rejected,message=permissão local")){
      if(isset($d->jobs[$p[0]])&&$d->jobs[$p[0]]['device_id']===(int)$p[1])$d->jobs[$p[0]]['delivery']='rejected';return new Result;
    }
    if(str_starts_with($s,'select id,kind,objective from ph_device_jobs where device_id')){
        $r=array_values(array_filter($d->jobs,fn($j)=>$j['device_id']==(int)$p[0]&&$j['generation']===$p[1]&&($j['delivery']==='pending'||($j['delivery']==='sent'&&$j['sent']<$p[2]))));
        usort($r,fn($a,$b)=>[$a['created'],$a['id']]<=>[$b['created'],$b['id']]);
        return new Result(isset($r[0])?array_intersect_key($r[0],array_flip(['id','kind','objective'])):false);
    }
    if(str_starts_with($s,'update ph_device_jobs set delivery=sent')){
        $j=$d->jobs[$p[1]]??null;if($j&&$j['device_id']==(int)$p[2])$d->jobs[$p[1]]=array_replace($j,['delivery'=>'sent','sent'=>$p[0]]);
        return new Result;
    }
    if(str_starts_with($s,'update ph_device_jobs set delivery=?,message=?')){
        $j=$d->jobs[$p[2]]??null;
        if($j&&$j['device_id']==(int)$p[3]&&$j['generation']===$p[4]&&in_array($j['delivery'],['pending','sent','expired'],true))
            $d->jobs[$p[2]]=array_replace($j,['delivery'=>$p[0],'message'=>$p[1]]);
        return new Result;
    }
    if(str_starts_with($s,'update ph_device_jobs set delivery=accepted,job_status')){
        $j=$d->jobs[$p[4]]??null;
        if($j&&$j['device_id']==(int)$p[5]&&$j['generation']===$p[6]&&in_array($j['delivery'],['sent','accepted','expired'],true))
            $d->jobs[$p[4]]=array_replace($j,['delivery'=>'accepted','job_status'=>$p[0],'progress'=>$p[1],'result'=>$p[2],'error'=>$p[3]]);
        return new Result;
    }
    throw new LogicException("Fixture SQL not implemented: ".$sql);
}
function throttle(string $type,string $identity,int $max,int $period): void {}
function txt(string $field,int $limit,bool $required=true): string {
    $v=$_POST[$field]??'';if(!is_string($v)||strlen($v)>$limit||($required&&trim($v)===''))throw new DomainException('Campo inválido');return trim($v);
}
function notice(string $text): void {}
function go(string $route): never {throw new Redirected($route);}
$source=$argv[1]??dirname(__DIR__).'/storage/account-devices.php';
require $source;
function check(bool $v,string $label): void {if(!$v)throw new RuntimeException("FAIL: ".$label);echo "PASS: ".$label."\n";}
function rejects(callable $fn,string $label): void {
    try{$fn();}catch(DomainException){check(true,$label);return;}throw new RuntimeException("FAIL: denied operation accepted: ".$label);
}
function submit(array $u,int $device,string $rid,string $kind='mission',string $obj='Fixture'): void {
    $_POST=['device'=>(string)$device,'request_id'=>$rid,'kind'=>$kind,'chat_id'=>$p[6]??null,'objective'=>$obj];
    try{acc_web_action('device_submit',$u);}catch(Redirected $r){if($r->getMessage()==='operation')return;throw $r;}
}
function code(array $u): string {
    try{acc_web_action('device_code',$u);}catch(Redirected $r){if($r->getMessage()!=='devices')throw $r;}
    return $_SESSION['activation_code'];
}
function enroll(string $code,string $token,string $gen): int {
    return acc_device(['action'=>'enroll','setup_key'=>$code,'device_token'=>$token,'generation'=>$gen,'device_name'=>'Fixture PC'])['device_id'];
}
function device(string $token,string $gen,string $action,array $extra=[]): array {
    return acc_device(['action'=>$action,'device_token'=>$token,'generation'=>$gen]+$extra);
}
$a=['id'=>1,'name'=>'A','email'=>'a@example.invalid','status'=>'active','role'=>'client','plan_id'=>1];$b=['id'=>2,'name'=>'B','email'=>'b@example.invalid','status'=>'active','role'=>'client','plan_id'=>2];
$owner=['id'=>3,'status'=>'active','role'=>'owner','plan_id'=>null];$noPlan=['id'=>4,'status'=>'active','role'=>'client','plan_id'=>null];
$db=db();$db->users=[1=>$a,2=>$b,3=>$owner,4=>$noPlan];$_SESSION=[];
check(entitlement($a)&&!entitlement($owner)&&!entitlement($noPlan),'client active plan only entitlement');
check(acc_str('A🙂B',4)==='A'&&acc_str('A🙂B',5)==='A🙂'&&acc_str("\xff",10)==='','UTF-8 byte truncation retains valid codepoints');
rejects(fn()=>code($noPlan),'no-plan user cannot generate enrollment');
$ca=code($a);$cb=code($b);
$ta=str_repeat('A',43);$tb=str_repeat('B',43);$ga=str_repeat('a',32);$gb=str_repeat('b',32);$gc=str_repeat('c',32);
check(acc_secret($ca)&&!isset($db->codes[$ca])&&isset($db->codes[hash('sha256',$ca)]),'activation code stored only by hash');
$ida=enroll($ca,$ta,$ga);$idb=enroll($cb,$tb,$gb);
check($ida!==$idb&&$db->devices[$ida]['user_id']===1&&$db->devices[$idb]['user_id']===2,'device enrollment bound to account');
check($db->devices[$ida]['token_hash']===hash('sha256',$ta)&&$db->devices[$ida]['token_hash']!==$ta,'device token stored only by hash');
check(enroll($ca,$ta,$ga)===$ida&&count($db->devices)===2,'same-token lost-response retry is idempotent');
rejects(fn()=>enroll($ca,str_repeat('C',43),$ga),'used code cannot enroll a different token');
rejects(fn()=>enroll(code($a),$tb,$ga),'same device credential cannot be registered to different account');
$expired=code($a);$db->codes[hash('sha256',$expired)]['expires']=time()-1;
rejects(fn()=>enroll($expired,str_repeat('D',43),$ga),'expired code rejected');
rejects(fn()=>device($ta,$ga,'poll'),'unenrolled device must activate to poll');
device($ta,$ga,'activate');device($tb,$gb,'activate');
$policy=['snapshot'=>['policy'=>['mission'=>true,'computer'=>false]]];
device($ta,$ga,'poll',$policy);device($tb,$gb,'poll',$policy);
$rid=str_repeat('1',32);$rid2=str_repeat('2',32);
rejects(fn()=>submit($b,$ida,$rid),'foreign client cannot send to A');
rejects(fn()=>submit($owner,$ida,$rid),'owner cannot send to customer device');
rejects(fn()=>submit($a,$ida,$rid,'computer'),'local computer permission enforced');
submit($a,$ida,$rid);submit($a,$ida,$rid);
check(count($db->jobs)===1,'duplicate current-generation submission creates one job');
rejects(fn()=>submit($a,$ida,$rid,'mission','Other'),'same request ID cannot change objective');
submit($b,$idb,$rid2);
$out=device($tb,$gb,'poll',$policy);
check($out['command']['id']===$rid2&&$out['command']['generation']===$gb,'B poll sees B job only');
$out=device($ta,$ga,'poll',$policy);
check($out['command']['id']===$rid&&$out['command']['generation']===$ga,'A poll sees A job only');
check(device($ta,$ga,'poll',$policy)['command']===null,'immediate duplicate poll does not redeliver');
$db->jobs[$rid]['sent']=time()-11;
check(device($ta,$ga,'poll',$policy)['command']['id']===$rid,'lost acknowledgement permits same job redelivery');
device($tb,$gb,'ack',['ack'=>['id'=>$rid,'accepted'=>false]]);
check($db->jobs[$rid]['delivery']==='sent','foreign acknowledgement cannot modify A job');
device($tb,$gb,'poll',['snapshot'=>['policy'=>['mission'=>true], 'jobs'=>[['request_id'=>$rid,'status'=>'completed','result'=>'FOREIGN']]]]);
check($db->jobs[$rid]['result']==='','foreign snapshot cannot modify A job');
device($ta,$ga,'ack',['ack'=>['id'=>$rid,'accepted'=>true]]);
device($ta,$ga,'ack',['ack'=>['id'=>$rid,'accepted'=>false]]);
check($db->jobs[$rid]['delivery']==='accepted','accepted acknowledgement is idempotent');
device($ta,$ga,'poll',['snapshot'=>['policy'=>['mission'=>true], 'jobs'=>[['request_id'=>$rid,'status'=>'completed','result'=>'A-PRIVATE-FIXTURE']]]]);
check($db->jobs[$rid]['result']==='A-PRIVATE-FIXTURE','matching generation snapshot recorded');
$chatid=str_repeat('7',32);$chatpol=['snapshot'=>['policy'=>['chat'=>true,'mission'=>true],'client_version'=>'v4.0.12']];
rejects(fn()=>submit($a,$ida,$chatid,'chat'),'legacy poll never authorizes chat');
device($ta,$ga,'poll',$chatpol);
check($db->devices[$ida]['allow_chat']===1&&$db->devices[$ida]['client_version']==='v4.0.12','local explicit chat and version recorded');
rejects(fn()=>submit($b,$ida,$chatid,'chat'),'foreign client cannot send chat');
submit($a,$ida,$chatid,'chat','Olá Paty');
check(device($ta,$ga,'poll',$chatpol)['command']['kind']==='chat','owned chat delivered to correct device');
device($ta,$ga,'ack',['ack'=>['id'=>$chatid,'accepted'=>true]]);
device($ta,$ga,'poll',['snapshot'=>['policy'=>['chat'=>true,'mission'=>true],'jobs'=>[['request_id'=>$chatid,'status'=>'completed','result'=>'Resposta local QA']]]]);
check($db->jobs[$chatid]['result']==='Resposta local QA','real chat result recorded');
$chatid2=str_repeat('8',32);submit($a,$ida,$chatid2,'chat');
check(device($ta,$ga,'poll',$policy)['command']===null&&!$db->devices[$ida]['allow_chat']&&$db->devices[$ida]['client_version']==='','old client or revocation never receives chat');
$cid=str_repeat('c',32);$cid2=str_repeat('d',32);$msgid=str_repeat('f',32);$stamp='2026-12-30T03:00:00+00:00';
$c=['id'=>$cid,'title'=>'Conversa privada A','updated_at'=>$stamp,'status'=>'idle','total'=>1];$c2=['id'=>$cid2,'title'=>'Conversa privada B','updated_at'=>$stamp,'status'=>'idle','total'=>1];
$m=['id'=>$msgid,'role'=>'user','text'=>str_repeat('🙂',64000),'time'=>$stamp,'provider'=>'','model'=>''];
$h=['policy'=>['history'=>true,'chat'=>true,'mission'=>true],'chat_sync'=>['catalog'=>[$c],'catalog_complete'=>true,'page'=>['chat_id'=>$cid,'offset'=>0,'messages'=>[$m]]]];
$old=$h;$old['policy']['history']=false;device($ta,$ga,'poll',['snapshot'=>$old]);check(!$db->chats&&!$db->messages,'history opt-out ignores payload');
device($ta,$ga,'poll',['snapshot'=>$h]);check(count($db->chats)===1&&count($db->messages)===1&&strlen(array_values($db->messages)[0]['text'])===256000,'history preserves long Unicode and private catalog');
device($ta,$ga,'poll',['snapshot'=>$h]);check(count($db->messages)===1,'page replay idempotent');
$hb=$h;$hb['chat_sync']['catalog']=[$c2];$hb['chat_sync']['page']['chat_id']=$cid2;device($tb,$gb,'poll',['snapshot'=>$hb]);check(count($db->chats)===2&&count($db->messages)===2,'device catalogs isolated');
$before=count($db->messages);$denied=device($ta,$ga,'poll',['snapshot'=>['policy'=>['history'=>true,'chat'=>true],'chat_sync'=>['catalog'=>[],'catalog_complete'=>false,'page'=>['chat_id'=>$cid2,'offset'=>0,'messages'=>[$m]]]]]);check(($denied['history_ok']??null)===false&&count($db->messages)===$before,'foreign chat page denied without dropping the connection');
$rhist=str_repeat('9',32);$_POST=['device'=>(string)$ida,'request_id'=>$rhist,'kind'=>'chat','objective'=>'Continue conversa','chat_id'=>$cid2];rejects(fn()=>acc_web_action('device_submit',$a),'foreign chat id cannot be submitted');
$_POST['chat_id']=$cid;try{acc_web_action('device_submit',$a);}catch(Redirected){};$cmd=device($ta,$ga,'poll',['snapshot'=>$h])['command'];check($cmd['chat_id']===$cid&&$cmd['kind']==='chat','existing local chat id delivered with exact authorized target');
device($ta,$ga,'ack',['ack'=>['id'=>$rhist,'accepted'=>true,'chat_id'=>$cid]]);
$rnew=str_repeat('a',32);$_POST=['device'=>(string)$ida,'request_id'=>$rnew,'kind'=>'chat','objective'=>'Nova conversa','chat_id'=>''];try{acc_web_action('device_submit',$a);}catch(Redirected){};$cmd=device($ta,$ga,'poll',['snapshot'=>$h])['command'];check($cmd['chat_id']===''&&$cmd['kind']==='chat','new chat command has explicit empty id');
device($ta,$ga,'ack',['ack'=>['id'=>$rnew,'accepted'=>true,'chat_id'=>$cid]]);check($db->jobs[$rnew]['chat_id']===$cid,'ack maps new conversation to local id');
$partial=$h;$partial['chat_sync']=['catalog'=>[],'catalog_complete'=>false];device($ta,$ga,'poll',['snapshot'=>$partial]);check(count($db->chats)===2,'partial catalog never deletes existing history');
$del=$h;$del['chat_sync']=['catalog'=>[],'catalog_complete'=>false,'deleted'=>[$cid]];device($ta,$ga,'poll',['snapshot'=>$del]);check(count($db->chats)===1&&count($db->messages)===1,'explicit deletion prunes only owned device history');
device($ta,$ga,'poll',['snapshot'=>$h]);$complete=$h;$complete['chat_sync']=['catalog'=>[],'catalog_complete'=>true];device($ta,$ga,'poll',['snapshot'=>$complete]);check(count($db->chats)===1,'full catalog deletes departed chats only on current device');
device($ta,$ga,'poll',['snapshot'=>$h]);device($ta,$ga,'poll',$policy);check(count($db->chats)===1&&count($db->messages)===1&&!$db->devices[$ida]['allow_history'],'history opt-out purges synced contents');
// Dedicated updater: only a fixed verb, per-device explicit permission and exact request ID.
$up=str_repeat('b',32);$up2=str_repeat('c',32);$up3=str_repeat('d',32);$up4=str_repeat('e',32);
function update_request(array $u,int $id,string $rid,bool $confirm=true):void{$_POST=['device'=>(string)$id,'request_id'=>$rid,'objective'=>'https://evil.invalid/payload','confirm_update'=>$confirm?'1':'0'];try{acc_web_action('device_update',$u);}catch(Redirected $e){if($e->getMessage()!=='operation')throw $e;}}
function cancel_update(array $u,int $id,string $rid):void{$_POST=['device'=>(string)$id,'job'=>$rid];try{acc_web_action('device_update_cancel',$u);}catch(Redirected $e){if($e->getMessage()!=='operation')throw $e;}}
rejects(fn()=>update_request($a,$ida,$up),'legacy client never authorizes update');
$upol=['snapshot'=>['policy'=>['update'=>true,'mission'=>true],'client_version'=>'v4.0.17']];device($ta,$ga,'poll',$upol);
check($db->devices[$ida]['allow_update']===1,'explicit local updater permission recorded');check(device($ta,$ga,'poll',$upol)['policy_ack']===['chat'=>false,'history'=>false,'update'=>true,'settings'=>false],'persisted account policy ACK true/false exact');
rejects(fn()=>submit($a,$ida,$up,'update','arbitrary verb'),'generic submit cannot issue update');
rejects(fn()=>update_request($a,$ida,$up,false),'explicit update confirmation required');
rejects(fn()=>update_request($b,$ida,$up),'foreign client cannot update device');
update_request($a,$ida,$up);update_request($a,$ida,$up);check($db->jobs[$up]['objective']==='update'&&$db->jobs[$up]['kind']==='update','same request idempotent, server ignores untrusted objective');
rejects(fn()=>update_request($a,$ida,$up2),'duplicate pending update denied');$_POST=['device'=>(string)$ida,'job'=>$up];rejects(fn()=>acc_web_action('device_cancel',$a),'generic cancel cannot target updater');check($db->jobs[$up]['delivery']==='pending','generic cancel preserves special job');
rejects(fn()=>cancel_update($b,$ida,$up),'foreign update cancellation denied');
cancel_update($a,$ida,$up);check($db->jobs[$up]['delivery']==='cancelled','pending update cancelled');
update_request($a,$ida,$up2);$command=device($ta,$ga,'poll',$upol)['command'];check($command===['id'=>$up2,'kind'=>'update','objective'=>'update','generation'=>$ga],'fixed four-key command sent to selected PC');
rejects(fn()=>cancel_update($a,$ida,$up2),'delivered update cannot be cancelled remotely');
device($ta,$ga,'ack',['ack'=>['id'=>$up2,'accepted'=>true]]);device($ta,$ga,'poll',['snapshot'=>['policy'=>['update'=>true],'jobs'=>[['request_id'=>$up2,'kind'=>'update','status'=>'installing','progress'=>'Aplicando pacote']]]]);check($db->jobs[$up2]['job_status']==='installing','actual progress recorded');
rejects(fn()=>update_request($a,$ida,$up3),'installing update blocks another request');
device($ta,$ga,'poll',['snapshot'=>['policy'=>['update'=>true],'client_version'=>'v4.0.18','jobs'=>[['request_id'=>$up2,'kind'=>'update','status'=>'completed','result'=>'Versão confirmada']]]]);check($db->jobs[$up2]['job_status']==='completed'&&$db->devices[$ida]['client_version']==='v4.0.18','completion and version separately reported');
update_request($a,$ida,$up3);$sameSecond=str_repeat('f',32);$db->jobs[$sameSecond]=array_replace($db->jobs[$up3],['id'=>$sameSecond,'delivery'=>'accepted','job_status'=>'completed']);rejects(fn()=>update_request($a,$ida,$up4),'same-second terminal row cannot hide active update');unset($db->jobs[$sameSecond]);check(device($ta,$ga,'poll',$policy)['command']===null&&!$db->devices[$ida]['allow_update']&&$db->jobs[$up3]['delivery']==='rejected','withdrawn permission prevents update dispatch');
$badConfig=['snapshot'=>['policy'=>['settings'=>true,'mission'=>true],'config_sync'=>['revision'=>'bad']]];
$answer=device($ta,$ga,'poll',$badConfig);check(($answer['config_ok']??null)===false&&$db->devices[$ida]['allow_settings']===1,'invalid config page explicitly NACKed without breaking poll');check($answer['policy_ack']['settings']===true,'policy ACK independent of config validation');
$badShape=['snapshot'=>['policy'=>['settings'=>true,'mission'=>true],'config_sync'=>['revision'=>str_repeat('e',64),'values'=>['appearance'=>'malformed']]]];$answer=device($ta,$ga,'poll',$badShape);check(($answer['config_ok']??null)===false&&$answer['ok'],'malformed nested config NACK preserves poll');
rejects(fn()=>submit($a,$ida,str_repeat('8',32),'settings','arbitrary command'),'generic submit cannot invoke settings');
$answer=device($ta,$ga,'poll',$policy);check(!$db->devices[$ida]['allow_settings'],'legacy/withdrawn settings permission disabled');check($answer['policy_ack']===['chat'=>false,'history'=>false,'update'=>false,'settings'=>false],'withdrawn and omitted flags acknowledged false');
rejects(fn()=>device($ta,$ga,'settings_fetch',['request_id'=>str_repeat('8',32),'offset'=>0]),'settings fetch disabled after opt-out');
// Remote receipt/control uses exact current-generation job and explicit local opt-in.
$controlTarget=substr(hash('sha256','fixture-control-target'),0,32);$controlId=substr(hash('sha256','fixture-control-command'),0,32);
submit($a,$ida,$controlTarget);
device($ta,$ga,'poll',$policy);
device($ta,$ga,'ack',['ack'=>['id'=>$controlTarget,'accepted'=>true]]);
$receipt=['counts'=>['concluida'=>1,'agents_total'=>2,'agents_done'=>2],'artifacts'=>[
 ['name'=>'Planilha.xlsx','format'=>'XLSX','sha256'=>str_repeat('a',64),'bytes'=>123,'validated'=>true,'raw'=>'never forwarded'],
 ['name'=>'C:'.chr(92).'Private.xlsx','format'=>'XLSX','sha256'=>str_repeat('b',64),'bytes'=>20,'validated'=>true],
 ['name'=>'bad.xlsx','format'=>'XLSX','sha256'=>'bad','bytes'=>5,'validated'=>true]],'delivery_incomplete'=>false];
$snap=['snapshot'=>['policy'=>['mission'=>true,'control'=>false],'jobs'=>[['request_id'=>$controlTarget,'kind'=>'mission','status'=>'queued','hold'=>false,'task_receipt'=>$receipt]]]];
device($ta,$ga,'poll',$snap);
$row=json_decode($db->jobs[$controlTarget]['evidence_json'],true);check(count($row['artifacts'])===1&&$row['artifacts'][0]['name']==='Planilha.xlsx'&&!isset($row['artifacts'][0]['raw']),'validated task receipt is bounded and strips paths/private fields');
function task_control_request(array $u,int $device,string $target,string $rid,string $op):void{
 $_POST=['device'=>(string)$device,'job'=>$target,'request_id'=>$rid,'operation'=>$op];try{acc_web_action('device_job_control',$u);}catch(Redirected $r){}
}
rejects(fn()=>task_control_request($a,$ida,$controlTarget,$controlId,'pause'),'old device cannot control without explicit local grant');
$snap['snapshot']['policy']['control']=true;$snap['snapshot']['control_revision']=str_repeat('f',32);
check(device($ta,$ga,'poll',$snap)['policy_ack']['control']===true,'local task control capability acknowledged');
rejects(fn()=>task_control_request($b,$ida,$controlTarget,$controlId,'pause'),'wrong account cannot control task');
task_control_request($a,$ida,$controlTarget,$controlId,'pause');
$command=device($ta,$ga,'poll',$snap)['command'];check($command['kind']==='control'&&$command['id']===$controlId&&json_decode($command['objective'],true)===['target'=>$controlTarget,'operation'=>'pause','revision'=>str_repeat('f',32)],'control only targets existing relay request');
device($ta,$ga,'ack',['ack'=>['id'=>$controlId,'accepted'=>true,'message'=>'Pausa aplicada']]);
check($db->jobs[$controlTarget]['message']==='Pausa aplicada'&&$db->jobs[$controlTarget]['job_status']==='queued','control acknowledgement attached to target without claiming execution status');
$snap['snapshot']['jobs'][0]['hold']=true;device($ta,$ga,'poll',$snap);
check(in_array('resume',portal_task_controls($db->devices[$ida],$db->jobs[$controlTarget]),true),'held queue job exposes resume');
$staleControl=substr(hash('sha256','fixture-stale-grant'),0,32);
task_control_request($a,$ida,$controlTarget,$staleControl,'resume');
$snap['snapshot']['control_revision']=str_repeat('e',32);
check(device($ta,$ga,'poll',$snap)['command']===null&&$db->jobs[$staleControl]['delivery']==='rejected','previous grant control retired before dispatch after regrant');
device($tb,$gb,'poll',['snapshot'=>['policy'=>['control'=>true],'control_revision'=>str_repeat('d',32)]]);
settings_clear_user((int)$a['id']);
check($db->devices[$ida]['allow_task_control']===0&&$db->devices[$ida]['task_control_revision']===''&&$db->devices[$idb]['allow_task_control']===1,'account-wide password/block cleanup revokes only owned task-control grants');
$snap['snapshot']['policy']['control']=false;device($ta,$ga,'poll',$snap);
rejects(fn()=>task_control_request($a,$ida,$controlTarget,str_repeat('c',32),'resume'),'revocation prevents control');
// A schedule with an impossible calendar date must not become a different day.
check(work_schedule_timestamp('2028-02-29T09:30:00-03:00')===work_schedule_timestamp('2028-02-29T12:30Z'),'valid leap day and explicit timezone agree');
foreach(['2027-02-29T09:30Z','2028-02-30T09:30Z','2027-01-01T24:00Z','2027-01-01T10:60Z','2027-01-01T10:30:60Z','2027-01-01T10:30+14:01','2027-01-01T10:30+00:99','2027-01-01T10:30'] as $badSchedule)rejects(fn()=>work_schedule_timestamp($badSchedule),'impossible or missing timezone schedule rejected');
// Native work sync: bounded catalog, digest heartbeat, ownership and scheduling.
$wid=substr(hash('sha256','native-queue'),0,32);$wrev=str_repeat('e',32);
$counts=array_fill_keys(['missions','active','completed','failed','agents','agents_enabled','queue_total','queued','running','review','templates','workflows','operators'],0);$counts['missions']=2;$counts['agents']=6;$counts['queue_total']=1;
$future=time()+86400;
$workPayload=['counts'=>$counts,'states'=>['missions'=>['rascunho'=>2],'queue'=>['queued'=>1],'operators'=>[]],'queue_policy'=>['enabled'=>true,'paused'=>false,'can_dispatch'=>true,'can_computer'=>false,'desktop_available'=>false],
 'summary'=>['goals'=>2],'missions'=>[['id'=>str_repeat('1',32),'title'=>'C:'.chr(92).'Private'.chr(92).'secret.txt','status'=>'rascunho','objective'=>'DO NOT SHARE']],
 'agents'=>[['id'=>str_repeat('2',32),'name'=>'Equipe','enabled'=>true,'role'=>'PRIVATE']],
 'queue'=>[['id'=>$wid,'title'=>'Etapa','kind'=>'mission','status'=>'queued','hold'=>false,'not_before'=>$future,'controls'=>['cancel','pause']]],
 'operators'=>[],'templates'=>[],'workflows'=>[]];
$wire=json_encode($workPayload,JSON_UNESCAPED_UNICODE);$digest=hash('sha256',$wire);
$ws=['snapshot'=>['policy'=>['work'=>true,'work_control'=>true,'mission'=>true],
 'work_sync'=>['revision'=>$wrev,'digest'=>$digest,'control'=>true,'payload'=>$wire]]];
$answer=device($ta,$ga,'poll',$ws);check($answer['work_ack']===$digest&&$answer['policy_ack']['work_control']===true,'real work snapshot acknowledged');
$work=work_read($db->devices[$ida]);check($work['counts']['missions']===2&&$work['counts']['agents']===6&&$work['queue'][0]['not_before']===$future,'exact local counts, future epoch and queue state preserved');
check(!str_contains(json_encode($work),'secret.txt')&&!str_contains(json_encode($work),'DO NOT SHARE')&&!str_contains(json_encode($work),'PRIVATE'),'workspace mirror strips paths/objectives/roles');
check(work_read($db->devices[$idb])===null,'other device does not receive local mirror');
$db->work[$ida.':'.$ga]['updated']=time()-31;
$stale=work_read($db->devices[$ida]);check($stale['stale']===true&&!$stale['allow_control']&&$stale['queue'][0]['controls']===[],'stale local catalog never grants controls');
unset($ws['snapshot']['work_sync']['payload']);check(device($ta,$ga,'poll',$ws)['work_ack']===$digest,'unchanged mirror acknowledges digest heartbeat without payload');
$ws['snapshot']['work_sync']['digest']=str_repeat('a',64);check(device($ta,$ga,'poll',$ws)['work_ack']===null,'unseen digest cannot assert freshness');
$ws['snapshot']['work_sync']['digest']=$digest;
device($ta,$ga,'poll',$ws);
$badRid=substr(hash('sha256','work-invalid-schedule'),0,32);
$_POST=['device'=>(string)$ida,'request_id'=>$badRid,'revision'=>$wrev,'kind'=>'mission','objective'=>'Tarefa de teste','not_before'=>'2027-02-30T10:00Z'];
rejects(fn()=>acc_web_action('device_work_enqueue',$a),'invalid calendar date cannot enqueue work');
check(!isset($db->jobs[$badRid]),'invalid date produces no job or side effect');
$_POST=['device'=>(string)$ida,'request_id'=>substr(hash('sha256','work-pause'),0,32),'revision'=>$wrev,'source'=>'queue','target'=>$wid,'operation'=>'pause'];
rejects(fn()=>acc_web_action('device_work_control',$b),'foreign account cannot use local work controls');
try{acc_web_action('device_work_control',$a);}catch(Redirected $r){}
$wcommand=device($ta,$ga,'poll',$ws)['command'];check($wcommand['kind']==='work_control'&&json_decode($wcommand['objective'],true)['target']===$wid,'local control uses exact grant-bound target');
$ws['snapshot']['policy']['work']=false;$ws['snapshot']['policy']['work_control']=false;unset($ws['snapshot']['work_sync']);
device($ta,$ga,'poll',$ws);check(work_read($db->devices[$ida])===null,'opt-out deletes work metadata');
// Owner- and generation-bound power requests, actual authenticated poll and ACK.
$prev=str_repeat('7',32);
$power=['snapshot'=>['policy'=>['power'=>true],'power_sync'=>['revision'=>$prev,'busy'=>false]]];
$offPower=['snapshot'=>['policy'=>['power'=>false]]];
function power_request_fixture(array $u,int $device,string $gen,string $rev,string $rid,string $op='lock',bool $confirm=true):void{
 $_POST=['device'=>(string)$device,'generation'=>$gen,'revision'=>$rev,'request_id'=>$rid,'operation'=>$op,'confirm_power'=>$confirm?$op:''];
 try{acc_web_action('device_power',$u);}catch(Redirected $e){if($e->getMessage()!=='operation')throw $e;}
}
$powerRid=substr(hash('sha256','power-1'),0,32);
rejects(fn()=>power_request_fixture($a,$ida,$ga,$prev,$powerRid),'power default off');
check(device($ta,$ga,'poll',$power)['policy_ack']['power']===true,'native explicit power grant confirmed');
rejects(fn()=>power_request_fixture($b,$ida,$ga,$prev,$powerRid),'foreign account cannot send power command');
rejects(fn()=>power_request_fixture($a,$ida,$ga,$prev,$powerRid,'lock',false),'power requires per-operation confirmation');
rejects(fn()=>power_request_fixture($a,$ida,$ga,$prev,$powerRid,'cmd'),'no arbitrary power operation');
rejects(fn()=>power_request_fixture($a,$ida,$gc,$prev,$powerRid),'wrong generation rejected');
$db->power[$ida.':'.$ga]['updated']=time()-POWER_FRESH;
rejects(fn()=>power_request_fixture($a,$ida,$ga,$prev,$powerRid),'stale grant rejected');
$busyPower=$power;$busyPower['snapshot']['power_sync']['busy']=true;device($ta,$ga,'poll',$busyPower);
rejects(fn()=>power_request_fixture($a,$ida,$ga,$prev,$powerRid,'shutdown'),'busy Central rejected');
device($ta,$ga,'poll',$power);
power_request_fixture($a,$ida,$ga,$prev,$powerRid,'restart');
power_request_fixture($a,$ida,$ga,$prev,$powerRid,'restart');
$powerRid2=substr(hash('sha256','power-2'),0,32);
rejects(fn()=>power_request_fixture($a,$ida,$ga,$prev,$powerRid2),'only one pending request per computer');
check(device($tb,$gb,'poll',$power)['command']===null,'another device cannot receive requested power command');
$pc=device($ta,$ga,'poll',$power)['command'];$po=json_decode($pc['objective'],true);
check($pc['id']===$powerRid&&$pc['kind']==='power'&&$po['operation']==='restart'&&$po['revision']===$prev&&$po['expires']<=time()+POWER_TTL,'exact bounded command delivered to owner device');
check(device($ta,$ga,'poll',$power)['command']===null,'sent action is never replayed');
device($tb,$gb,'ack',['ack'=>['id'=>$powerRid,'kind'=>'power','accepted'=>true,'message'=>'wrong device']]);
check($db->powerRequests[$powerRid]['status']==='sent','another device cannot acknowledge command');
device($ta,$ga,'ack',['ack'=>['id'=>$powerRid,'kind'=>'power','accepted'=>true,'message'=>'Windows aceitou a solicitação; efeito não verificado.']]);
check($db->powerRequests[$powerRid]['status']==='accepted','receipt records acceptance, not completed effect');
$db->powerRequests[$powerRid]['expires']=time()-1;
power_request_fixture($a,$ida,$ga,$prev,$powerRid2);
$db->powerRequests[$powerRid2]['expires']=time()-1;
check(device($ta,$ga,'poll',$power)['command']===null&&$db->powerRequests[$powerRid2]['status']==='expired','expired action never dispatched');
$powerRid3=substr(hash('sha256','power-3'),0,32);
power_request_fixture($a,$ida,$ga,$prev,$powerRid3);
check(device($ta,$ga,'poll',$offPower)['command']===null&&$db->powerRequests[$powerRid3]['status']==='cancelled','local revocation cancels pending power');
rejects(fn()=>power_request_fixture($a,$ida,$ga,$prev,$powerRid3),'revoked grant cannot submit');
device($ta,$ga,'poll',$policy);
$rid3=str_repeat('3',32);submit($a,$ida,$rid3);
device($ta,$gc,'activate');
check($db->jobs[$rid3]['delivery']==='cancelled','generation change retires pending tasks');
rejects(fn()=>device($ta,$ga,'poll',$policy),'stale generation cannot poll');
device($ta,$gc,'poll',$policy);
rejects(fn()=>submit($a,$ida,$rid3),'cancelled request ID cannot falsely report new delivery');
$_POST=['device'=>(string)$ida];
rejects(fn()=>acc_web_action('device_revoke',$b),'other account cannot revoke device');
try{acc_web_action('device_revoke',$a);}catch(Redirected $r){if($r->getMessage()!=='devices')throw $r;}
rejects(fn()=>device($ta,$gc,'activate'),'revoked token cannot reactivate');
$db->users[2]['status']='blocked';
rejects(fn()=>device($tb,$gb,'poll',$policy),'blocked account cannot poll');
check($db->devices[$ida]['revoked']===1,'own portal revoke recorded');
$db->users[2]['status']='active';$db->users[2]['plan_id']=null;
$_POST=['device'=>(string)$idb];
try{acc_web_action('device_revoke',$db->users[2]);}catch(Redirected $r){if($r->getMessage()!=='devices')throw $r;}
check($db->devices[$idb]['revoked']===1,'own device can be revoked after plan loss');
echo "All protocol fixture checks passed. No MySQL concurrency/HTTP or live deployment was tested.\n";
