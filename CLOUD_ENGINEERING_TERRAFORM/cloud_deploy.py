"""V19 real AWS deployment and verification. Windows CMD entry: Deploy_AWS.cmd.
No credentials are printed or written to logs; no local Compose volumes touched.
Each stage checks actual exit codes. Cloud provisioning is never assumed successful.
"""
from __future__ import annotations
import argparse
import base64
import datetime as dt
import ipaddress
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
import urllib.parse
import http.cookiejar
import webbrowser

TF = Path(__file__).resolve().parent
ROOT = TF.parent
STAMP = dt.datetime.now().strftime('%Y%m%d-%H%M%S')
EVIDENCE = TF / 'evidence' / STAMP
EVIDENCE.mkdir(parents=True, exist_ok=True)
CREDENTIAL = TF / 'Credential_file.json'
IDENTITY = TF / 'deployment_identity.json'
ACCESS = TF / 'AWS_Access_Details.txt'
OVERRIDE = TF / 'runtime.auto.tfvars.json'
KUBECONFIG = TF / 'kubeconfig.v19'
ENV = os.environ.copy()
# Suppress pagers and automatic CLI prompts; preserve operator's local AWS SSO cache.
# Refuse ambient overrides which can silently change the plan, state or endpoints.
for key in list(ENV):
    if key.startswith(('TF_CLI_ARGS','TF_VAR_','AWS_ENDPOINT_URL')) or key in ('TF_WORKSPACE','TF_DATA_DIR'):
        ENV.pop(key,None)
ENV.update(AWS_PAGER='', AWS_CLI_AUTO_PROMPT='off', TF_IN_AUTOMATION='1', TF_INPUT='0', KUBECONFIG=str(KUBECONFIG))
CFG: dict = {}
O: dict = {}
LOCAL_IMAGE = None
SECRET_VALUES: list[str] = []
STEP = 0
ANSI = False
if os.name == 'nt':
    try:
        import ctypes
        handle = ctypes.windll.kernel32.GetStdHandle(-11)
        mode = ctypes.c_uint()
        if ctypes.windll.kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
            ANSI = bool(ctypes.windll.kernel32.SetConsoleMode(handle, mode.value | 4))
    except Exception:
        pass
else:
    ANSI = sys.stdout.isatty()

class Blocked(RuntimeError): pass
class Cancelled(RuntimeError): pass

def say(text, color=None):
    colors = {'green':'32','red':'31','yellow':'33','white':'37'}
    print(f'\033[{colors[color]}m{text}\033[0m' if ANSI and color in colors else text, flush=True)

def redact(text):
    for secret in sorted(set(SECRET_VALUES),key=len,reverse=True):
        if len(secret) > 7:
            text = text.replace(secret, '[REDACTED]')
    # Never publish the generated local credential, state, kubeconfig or plan.
    return text

def record(text):
    with (EVIDENCE/'summary.txt').open('a',encoding='utf-8') as f:
        f.write(redact(str(text))+'\n')

def stage(text):
    global STEP
    STEP += 1
    say(f'\n{STEP}. {text}', 'white'); record(f'{STEP}. {text}')

def passed(text):
    say('=> '+text, 'green'); record('PASS: '+text)

def warn(text):
    say('=> '+text, 'yellow'); record('NOTICE: '+text)

def yn(prompt):
    while True:
        s = input(prompt+' [Y/N]: ').strip().upper()
        if s in ('Y','N'): return s == 'Y'
        say('Please enter Y or N.', 'yellow')

def require(ok, message):
    if not ok: raise Blocked(message)

def run(args, *, label=None, ok=(0,), data=None, sensitive=False, stream=False, timeout=7200, cwd=TF):
    """Never use shell=True. Sensitive subprocesses receive data via stdin only.
    Capture output to timestamped logs unless it contains secrets. Return actual
    stdout/exit code. Long Terraform/Docker operations stream actual progress."""
    args=[str(a) for a in args]
    exe=shutil.which(args[0])
    if exe: args[0]=exe
    label=label or re.sub(r'[^a-zA-Z0-9_-]','_',Path(args[0]).stem+'_'+'_'.join(args[1:3]))[:70]
    log=EVIDENCE/(f'{STEP:02d}_{label}.txt')
    try:
        if stream and not sensitive and data is None:
            # No secrets are supplied on command line. Provider output normally
            # masks sensitive fields; local evidence must still remain private.
            with subprocess.Popen(args,cwd=cwd,env=ENV,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
                                  text=True,encoding='utf-8',errors='replace') as p:
                lines=[]
                for line in p.stdout:
                    lines.append(line)
                    with log.open('a',encoding='utf-8') as f: f.write(redact(line))
                    if re.search(r'Creating|Still creating|Creation complete|Destroying|Still destroying|Destruction complete|Apply complete|Destroy complete|Successfully|error|ERROR|^#\d+.*(DONE|CACHED)|condition met|configured|created',line):
                        say(redact(line.rstrip()))
                rc=p.wait(); out=''.join(lines); err=''
        else:
            p=subprocess.run(args,cwd=cwd,env=ENV,input=data,text=True,encoding='utf-8',errors='replace',
                             capture_output=True,timeout=timeout)
            rc,out,err=p.returncode,p.stdout,p.stderr
            if not sensitive:
                with log.open('a',encoding='utf-8') as f: f.write(redact(out+'\n'+err))
        if rc not in ok:
            if not sensitive:
                say(redact((err or out)[-2500:]),'red')
            raise Blocked(f'{label} failed (exit {rc}); '+('sensitive output withheld.' if sensitive else f'see {log.name}.'))
        return out,rc
    except FileNotFoundError as e:
        raise Blocked(f'Executable not found: {args[0]}') from e
    except subprocess.TimeoutExpired as e:
        raise Blocked(f'{label} timed out; inspect AWS/cluster state before retrying.') from e

def aws(*args, label=None, sensitive=False, data=None):
    out,_=run(['aws',*args,'--output','json','--no-cli-pager'],label=label,sensitive=sensitive,data=data)
    return json.loads(out) if out.strip() else {}

def tf(*args, **kw): return run(['terraform',*args],**kw)
def kube(*args, **kw): return run(['kubectl','--kubeconfig',KUBECONFIG,*args],**kw)
def kube_json(*args,**kw): return json.loads(kube(*args,'-o','json',**kw)[0])

def read_tfvars():
    """The supplied tfvars uses simple JSON-compatible HCL literals only.
    Fail closed if user adds a complex expression instead of silently guessing."""
    result={}
    for line in (TF/'terraform.tfvars').read_text(encoding='utf-8-sig').splitlines():
        line=line.strip()
        if not line or line.startswith(('#','//')): continue
        m=re.fullmatch(r'([A-Za-z_]\w*)\s*=\s*(.+)',line)
        require(m is not None, 'terraform.tfvars must use one literal value per line.')
        try: result[m[1]]=json.loads(m[2])
        except ValueError as e: raise Blocked(f'Invalid literal for {m[1]} in terraform.tfvars') from e
    return result

def configure(mode):
    stage('Detecting project directory and tools...')
    say(f'=> Project path: {ROOT}','green'); say(f'=> Terraform path: {TF}','green')
    require((ROOT/'manage.py').is_file() and (ROOT/'apps/core/migrations/0021_billing_history.py').is_file(), 'V18.4 ERP source missing; merge patch into actual project.')
    if not yn('Is the detected project path correct?'): raise Cancelled('Project path rejected.')
    tools=['aws','terraform']+(['docker','kubectl'] if mode in ('deploy','plan') else ['kubectl'] if mode in ('verify','tunnel') else [])
    for t in tools: require(shutil.which(t),f'{t} is not installed or not on PATH.')
    version,_=run(['aws','--version']); require('aws-cli/2.' in version,'AWS CLI v2 is required.')
    tf('version')
    if mode in ('deploy','plan'):
        run(['docker','version']); out,_=run(['docker','info','--format','{{.OSType}}']); require(out.strip()=='linux','Start Docker Desktop Linux engine.')
        require((ROOT/'locks/dev.txt').is_file(),'Validated locks/dev.txt missing. Run local setup Option 1 first; no unpinned install.')
    if 'kubectl' in tools: run(['kubectl','version','--client'])
    passed('Project path and required tools verified.')
    stage('Preparing AWS credential configuration...')
    if not CREDENTIAL.exists():
        with CREDENTIAL.open('x',encoding='utf-8') as f:
            json.dump({'aws_profile':'','aws_account_id':'','authentication_method':''},f,indent=4)
            f.write('\n')
        say('A blank credential file has been generated at:','white'); say(str(CREDENTIAL),'green')
    else: say(f'Existing credential file preserved: {CREDENTIAL}')
    say('Please update the credentials and save the file. Use AWS CLI profile, 12-digit account ID, and sso or profile. Do not enter access keys/passwords.')
    while True:
        if not yn('Are the credentials updated and saved?'):
            say('Please update and save the credential file before continuing.'); continue
        try:
            obj=json.loads(CREDENTIAL.read_text(encoding='utf-8-sig'))
            require(set(obj)=={'aws_profile','aws_account_id','authentication_method'},'Credential file must contain exactly the three approved fields.')
            profile=obj['aws_profile']; account=obj['aws_account_id']; method=obj['authentication_method']
            require(isinstance(profile,str) and re.fullmatch(r'[A-Za-z0-9_.@+=-]{1,128}',profile),'Invalid AWS profile name.')
            require(isinstance(account,str) and re.fullmatch(r'\d{12}',account),'AWS account ID must be a 12-digit string.')
            require(method in ('sso','profile'),'authentication_method must be sso or profile.')
            CFG.update(read_tfvars(),profile=profile,account=account,method=method)
            require(re.fullmatch(r'[a-z]{2}-[a-z]+-\d',CFG['aws_region']),'Invalid commercial AWS region.')
            # Prevent environment credential precedence over the approved profile.
            for key in ('AWS_ACCESS_KEY_ID','AWS_SECRET_ACCESS_KEY','AWS_SESSION_TOKEN','AWS_SECURITY_TOKEN','AWS_DEFAULT_PROFILE','AWS_WEB_IDENTITY_TOKEN_FILE','AWS_ROLE_ARN','AWS_CONTAINER_CREDENTIALS_RELATIVE_URI','AWS_CONTAINER_CREDENTIALS_FULL_URI'):
                ENV.pop(key,None)
            ENV.update(AWS_PROFILE=profile,AWS_REGION=CFG['aws_region'],AWS_DEFAULT_REGION=CFG['aws_region'])
            profiles=run(['aws','configure','list-profiles'],sensitive=True)[0].splitlines()
            if profile not in profiles:
                if method=='sso' and yn('AWS SSO profile not found. Configure it now?'):
                    rc=subprocess.call(['aws','configure','sso','--profile',profile],env=ENV,cwd=TF)
                    require(rc==0,'AWS SSO configuration did not complete.')
                else: raise Blocked('Configure the named profile using AWS CLI first.')
            try: identity=aws('sts','get-caller-identity',sensitive=True)
            except Blocked:
                if method!='sso': raise
                say('AWS SSO session needs authentication; complete browser sign-in.')
                rc=subprocess.call(['aws','sso','login','--profile',profile],env=ENV,cwd=TF)
                require(rc==0,'AWS SSO login failed.')
                identity=aws('sts','get-caller-identity',sensitive=True)
            require(identity['Account']==account,'AWS caller account differs from the approved account ID.')
            break
        except (ValueError,KeyError,TypeError,Blocked) as e:
            say('=> Authentication/configuration blocked: '+str(e),'red')
            if not yn('Correct configuration and retry?'): raise Cancelled('AWS configuration not confirmed.')
    SECRET_VALUES.append(account)
    passed('AWS authentication successful; approved account and region verified.')
    expected={'account':account,'region':CFG['aws_region'],'project_id':CFG['project_id']}
    if IDENTITY.exists(): require(json.loads(IDENTITY.read_text())==expected,'Existing deployment identity differs. Restore original account/region/project ID; refusing to act.')
    elif (TF/'terraform.tfstate').exists(): raise Blocked('State exists without V19 identity file. Do not adopt unrelated state automatically.')
    elif mode not in ('deploy','plan'): raise Blocked('No V19 deployment identity exists.')
    return expected

def preflight(expected):
    # Only the documented root variable files and runner-owned overrides are accepted.
    unexpected=[p.name for p in TF.glob('*.auto.tfvars*') if p!=OVERRIDE]
    require(not unexpected and not (TF/'terraform.tfvars.json').exists(),'Unexpected auto-loaded variable files; review before proceeding.')
    stage('Checking AWS service eligibility and real resource specifications...')
    # Resolve public IPv4 automatically. Never open unrestricted ingress.
    with urllib.request.urlopen('https://checkip.amazonaws.com/',timeout=15) as res:
        ip=str(ipaddress.IPv4Address(res.read().decode().strip()))
    require(ipaddress.ip_address(ip).is_global,'Public IPv4 could not be verified.')
    CFG['operator_cidr']=ip+'/32'; SECRET_VALUES.append(ip)
    say(f'=> Detected operator public IPv4: {ip}/32')
    require(yn('Restrict AWS application and Kubernetes API access to this IP?'),'Operator IP was not approved.')
    region=CFG['aws_region']; name=CFG['project_id']
    require(re.fullmatch(r'[a-z][a-z0-9-]{2,18}[a-z0-9]',name),'Invalid stable project ID.')
    require(bool(CFG['certificate_arn'])==bool(CFG['application_domain']),'Set both certificate_arn and application_domain or neither.')
    zones=aws('ec2','describe-availability-zones','--filters','Name=state,Values=available')['AvailabilityZones']
    available=sorted(z['ZoneName'] for z in zones if z.get('ZoneType','availability-zone')=='availability-zone')
    require(len(available)>=2,'Two availability zones required.')
    offers=aws('ec2','describe-instance-type-offerings','--location-type','availability-zone','--filters',f'Name=instance-type,Values={CFG["instance_type"]}')['InstanceTypeOfferings']
    offered={x['Location'] for x in offers}; require(set(available[:2])<=offered,'EC2 type not offered in the two selected AZs.')
    instance=aws('ec2','describe-instance-types','--instance-types',CFG['instance_type'])['InstanceTypes'][0]
    require('x86_64' in instance['ProcessorInfo']['SupportedArchitectures'],'Cloud image is linux/amd64; select x86_64 EC2 type.')
    require(instance['MemoryInfo']['SizeInMiB']>=4096,'At least 4 GiB per worker required for this demo.')
    quota=aws('service-quotas','get-service-quota','--service-code','ec2','--quota-code','L-1216C47A')['Quota']['Value']
    require(quota>=2*instance['VCpuInfo']['DefaultVCpus'],'EC2 standard on-demand vCPU quota too low for two nodes.')
    passed(f'EC2 {CFG["instance_type"]} offered in {available[:2]}; standard vCPU quota {quota} (capacity not guaranteed).')
    # Choose a real orderable PostgreSQL 18 minor version at runtime, not an invented AMI/engine ID.
    pg=aws('rds','describe-orderable-db-instance-options','--engine','postgres','--db-instance-class',CFG['db_instance_class'])['OrderableDBInstanceOptions']
    major=str(CFG['postgres_version']); choices={p['EngineVersion'] for p in pg if (p['EngineVersion']==major or p['EngineVersion'].startswith(major+'.')) and (not CFG['db_multi_az'] or p.get('MultiAZCapable')) and p.get('SupportsStorageEncryption',False) and p.get('StorageType')=='gp3'}
    require(choices,'Requested PostgreSQL version/instance class/gp3/Multi-AZ combination is not orderable in this region.')
    selected=sorted(choices,key=lambda v:tuple(int(x) for x in re.findall(r'\d+',v)),reverse=True)[0]
    passed(f'RDS PostgreSQL {selected}, {CFG["db_instance_class"]}, encrypted gp3 is listed as orderable.')
    versions=aws('eks','describe-cluster-versions','--cluster-versions',CFG['kubernetes_version'])['clusterVersions']
    require(any(v.get('clusterVersion')==CFG['kubernetes_version'] and v.get('status',v.get('versionStatus','')).upper().replace('_','').replace('-','')=='STANDARDSUPPORT' for v in versions),'EKS requested Kubernetes version not in standard support; update terraform.tfvars after checking AWS.')
    passed(f'EKS {CFG["kubernetes_version"]} is listed in standard support.')
    cache=aws('elasticache','describe-cache-engine-versions','--engine','redis')['CacheEngineVersions']
    require(any(x['EngineVersion']==CFG['redis_version'] or x['EngineVersion'].startswith(CFG['redis_version']+'.') for x in cache),'Redis engine version not listed in region.')
    passed(f'Redis OSS {CFG["redis_version"]} engine listed; node-type availability is subject to provisioning.')
    # Read-only API permission checks. These cannot prove every create permission.
    
    for args in [('eks','list-clusters'),('elbv2','describe-load-balancers'),('ecr','describe-repositories'),('elasticache','describe-replication-groups'),('rds','describe-db-instances'),('s3api','list-buckets'),('iam','list-roles','--max-items','1'),('logs','describe-log-groups','--max-items','1'),('secretsmanager','list-secrets','--max-items','1'),('ssm','describe-instance-information')]:
        aws(*args,sensitive=True,label='preflight_'+args[0]+'_'+args[1])
    # Billing APIs can be unavailable for legacy accounts or restricted identities.
    try:
        plan_state=aws('freetier','get-account-plan-state',sensitive=True)
        safe_fields={k:v for k,v in plan_state.items() if k in ('accountPlanType','accountPlanStatus','accountPlanExpirationDate')}
        warn('AWS Free Tier plan metadata: '+json.dumps(safe_fields))
    except Blocked:
        warn('BLOCKED: Free Tier account plan metadata unavailable; verify credits/plan in AWS Billing before approval.')
    if CFG['certificate_arn']:
        cert=aws('acm','describe-certificate','--certificate-arn',CFG['certificate_arn'])['Certificate']
        d=CFG['application_domain']
        require(cert['Status']=='ISSUED' and any(d==n or (n.startswith('*.') and d.count('.')==n.count('.') and d.endswith(n[1:])) for n in cert['SubjectAlternativeNames']),'ACM certificate is not issued for configured domain.')
    passed('Read-only AWS service API checks completed.')
    warn('Account Free Plan restrictions, remaining credits, create permissions and physical capacity cannot all be guaranteed by read-only checks.')
    # Keep live values out of checked-in tfvars and validate provider account.
    if not IDENTITY.exists(): IDENTITY.write_text(json.dumps(expected,indent=2)+'\n')
    overrides={'aws_account_id':CFG['account'],'operator_cidr':CFG['operator_cidr'],'postgres_version':selected}
    OVERRIDE.write_text(json.dumps(overrides,indent=2)+'\n')
    # State/overrides remain private. Do not use unrelated state or workspaces.

def init_validate():
    stage('Initializing Terraform...')
    tf('init','-no-color','-input=false',label='terraform_init')
    passed('Terraform has been successfully initialized!')
    stage('Checking infrastructure configuration files...')
    tf('validate','-no-color',label='terraform_validate')
    passed('Success! The configuration is valid.')
    out,_=tf('workspace','show'); require(out.strip()=='default','Only the dedicated default workspace is supported.')

def check_existing():
    require(OVERRIDE.exists(),'Runtime Terraform values missing; preserve runtime.auto.tfvars.json for cleanup.')
    require(json.loads(OVERRIDE.read_text())['aws_account_id']==CFG['account'],'Stored runtime account mismatch.')

def plan_apply(destroy=False, plan_only=False):
    stage('Preparing AWS infrastructure '+('deletion' if destroy else 'creation')+' plan...')
    plan=TF/('destroy.tfplan' if destroy else 'deployment.tfplan')
    flags=['plan','-no-color','-input=false','-detailed-exitcode',f'-out={plan}']
    if destroy: flags+=['-destroy']
    output,rc=tf(*flags,ok=(0,2),label='terraform_plan',timeout=1800)
    summary=re.search(r'Plan: \d+ to add, \d+ to change, \d+ to destroy\.',output)
    passed(summary.group(0) if summary else 'No changes (Terraform exit 0).' if rc==0 else 'Plan created; review detailed report.')
    # Inspect exact saved plan before approval. Never print JSON containing sensitive values.
    plan_data=json.loads(tf('show','-json',plan,sensitive=True)[0])
    actions=[(x['address'],x['change']['actions']) for x in plan_data.get('resource_changes',[]) if x.get('mode')=='managed']
    if not destroy:
        require(not any('delete' in a for _,a in actions),'Deployment plan contains deletion/replacement; blocked to protect existing resources.')
        warn('AWS EKS, EC2, ALB, RDS, Redis, public IPv4, CloudWatch and Secrets Manager may incur charges. Free credits/quotas are not guaranteed.')
    else:
        require(not any('create' in a for _,a in actions),'Destroy plan unexpectedly creates resources.')
        warn('This permanently deletes this synthetic demo DB (no final snapshot), ECR images and managed infrastructure. Preserve required data first. S3 nonempty bucket is protected.')
    say(f'Review the plan report: {EVIDENCE}')
    if plan_only:
        warn('Plan-only mode: no AWS resources were created or changed. The saved plan remains private.')
        return
    if not yn('Do you approve '+('deleting the planned AWS resources?' if destroy else 'creating/updating the planned chargeable AWS resources?')): raise Cancelled('Saved plan not applied.')
    phrase='DESTROY' if destroy else 'APPLY'
    require(input(f'Type {phrase} to execute the reviewed saved plan: ').strip()==phrase,'Explicit confirmation not provided.')
    stage('Deleting the actual AWS infrastructure...' if destroy else 'Creating the actual AWS infrastructure...')
    # A saved plan cannot silently drift into a different plan at apply time.
    tf('apply','-no-color','-input=false',plan,label='terraform_apply',stream=True)
    passed('Terraform completed the approved saved plan.')
    # Saved plans can contain secrets. Remove only our generated plan on success.
    plan.unlink(missing_ok=True)

def outputs():
    global O
    raw=json.loads(tf('output','-json',sensitive=True)[0]); O={k:v['value'] for k,v in raw.items()}
    require(O.get('account')==CFG['account'] and O.get('region')==CFG['aws_region'] and O.get('project_id')==CFG['project_id'],'Terraform outputs do not match approved account/region/project.')
    return O

def wait_for(fn, description, seconds=600, interval=10):
    deadline=time.monotonic()+seconds; last=None
    while time.monotonic()<deadline:
        try:
            last=fn()
            if last: return last
        except (Blocked,urllib.error.URLError,TimeoutError,ValueError) as e: last=None
        time.sleep(interval)
    raise Blocked(f'Timeout waiting for {description}.')

def instance_info():
    groups=aws('autoscaling','describe-auto-scaling-groups','--auto-scaling-group-names',*O['node_asgs'])['AutoScalingGroups']
    ids=[i['InstanceId'] for g in groups for i in g['Instances'] if i['LifecycleState']=='InService']
    require(len(ids)>=2,'Expected at least two in-service EKS worker instances.')
    reservations=aws('ec2','describe-instances','--instance-ids',*ids)['Reservations']
    instances=[i for r in reservations for i in r['Instances']]
    require(len(instances)>=2 and all(i['State']['Name']=='running' for i in instances),'EC2 worker instances not running.')
    require(len({i['Placement']['AvailabilityZone'] for i in instances})>=2,'EC2 workers not distributed across two AZs.')
    return instances

def verify_infra():
    stage('Independently verifying actual AWS infrastructure...')
    vpc=aws('ec2','describe-vpcs','--vpc-ids',O['vpc_id'])['Vpcs'][0]; require(vpc['State']=='available','VPC unavailable.')
    passed('VPC is available.')
    cluster=aws('eks','describe-cluster','--name',O['cluster_name'])['cluster']; require(cluster['status']=='ACTIVE','EKS cluster not active.')
    for n in O['node_groups']:
        ng=aws('eks','describe-nodegroup','--cluster-name',O['cluster_name'],'--nodegroup-name',n)['nodegroup']; require(ng['status']=='ACTIVE','EKS node group not active.')
    instances=instance_info(); passed('EKS active; EC2 workers running in two Availability Zones.')
    lb=aws('elbv2','describe-load-balancers','--load-balancer-arns',O['alb_arn'])['LoadBalancers'][0]; require(lb['State']['Code']=='active','ALB is not active.')
    require(lb['DNSName']==O['alb_dns'],'ALB DNS mismatch.'); passed('Application Load Balancer active.')
    db=aws('rds','describe-db-instances','--db-instance-identifier',O['db_id'])['DBInstances'][0]
    require(db['DBInstanceStatus']=='available' and db['Engine']=='postgres' and db['EngineVersion'].startswith('18.') and db['StorageEncrypted'] and not db['PubliclyAccessible'],'RDS status/engine/encryption/privacy mismatch.')
    require(db['Endpoint']['Address']==O['db_host'],'RDS endpoint mismatch.'); passed(f'Private encrypted RDS PostgreSQL {db["EngineVersion"]} available.')
    cache=aws('elasticache','describe-replication-groups','--replication-group-id',O['redis_id'])['ReplicationGroups'][0]
    require(cache['Status']=='available' and cache['TransitEncryptionEnabled'] and cache['AtRestEncryptionEnabled'],'Redis unavailable or encryption disabled.')
    require(cache['NodeGroups'][0]['PrimaryEndpoint']['Address']==O['redis_host'],'Redis endpoint mismatch.'); passed('ElastiCache available with encryption.')
    aws('s3api','head-bucket','--bucket',O['bucket']); p=aws('s3api','get-public-access-block','--bucket',O['bucket'])['PublicAccessBlockConfiguration']; require(all(p.values()),'S3 public access protection incomplete.'); passed('Private S3 bucket exists.')
    repo=aws('ecr','describe-repositories','--repository-names',O['ecr_name'])['repositories'][0]; require(repo['repositoryUri']==O['ecr_url'],'ECR URI mismatch.'); passed('ECR repository verified.')
    for arn in (O['app_secret_arn'],O['db_master_secret_arn']): aws('secretsmanager','describe-secret','--secret-id',arn)
    passed('Secrets Manager application and RDS master secret metadata verified.')
    for arn in (cluster['roleArn'],): aws('iam','get-role','--role-name',arn.rsplit('/',1)[1])
    for n in O['node_groups']:
        arn=aws('eks','describe-nodegroup','--cluster-name',O['cluster_name'],'--nodegroup-name',n)['nodegroup']['nodeRole']; aws('iam','get-role','--role-name',arn.rsplit('/',1)[1])
    passed('EKS IAM cluster and worker roles verified.')
    alarms=aws('cloudwatch','describe-alarms','--alarm-names',*O['monitoring_alarms'])['MetricAlarms']; require(len(alarms)==len(O['monitoring_alarms']),'CloudWatch alarms missing.')
    groups=aws('logs','describe-log-groups','--log-group-name-prefix',O['log_group'])['logGroups']; require(any(g['logGroupName']==O['log_group'] for g in groups),'EKS CloudWatch log group missing.')
    passed('CloudWatch metric alarms and EKS control-plane log group verified (alarm data may still be warming up).')
    ids={i['InstanceId'] for i in instances}
    def ssm_online():
        listed=aws('ssm','describe-instance-information','--filters','Key=InstanceIds,Values='+','.join(sorted(ids)))['InstanceInformationList']
        return ids <= {i['InstanceId'] for i in listed if i['PingStatus']=='Online'}
    wait_for(ssm_online,'SSM agent registration',seconds=600)
    passed('Systems Manager agents online; no SSH key or port 22 required.')
    cmd=aws('ssm','send-command','--instance-ids',sorted(ids)[0],'--document-name','AWS-RunShellScript','--parameters',json.dumps({'commands':['uname -s']}))['Command']['CommandId']
    def ssm_result():
        result=aws('ssm','get-command-invocation','--command-id',cmd,'--instance-id',sorted(ids)[0])
        return result if result.get('Status')=='Success' and 'Linux' in result.get('StandardOutputContent','') else None
    wait_for(ssm_result,'read-only SSM command',seconds=120,interval=5)
    passed('Read-only SSM remote command executed on the actual EC2 node.')
    return instances

def secrets_get(arn):
    return json.loads(aws('secretsmanager','get-secret-value','--secret-id',arn,sensitive=True)['SecretString'])

def kapply(obj, sensitive=False):
    return kube('apply',*(['--server-side','--field-manager=erp-cloud'] if sensitive else []),'-f','-',data=json.dumps(obj),sensitive=sensitive,label='kubernetes_secret' if sensitive else 'kubernetes_apply')

def ns(): return 'erp-cloud'
def kn(*args,**kw): return kube('-n',ns(),*args,**kw)
def kn_json(*args,**kw): return json.loads(kn(*args,'-o','json',**kw)[0])

def connect_cluster():
    stage('Configuring secure Kubernetes access...')
    run(['aws','eks','update-kubeconfig','--name',O['cluster_name'],'--kubeconfig',KUBECONFIG,'--alias',O['project_id']],label='kubeconfig')
    kube('wait','--for=condition=Ready','nodes','--all','--timeout=600s',label='nodes_ready',stream=True)
    require(len(kube_json('get','nodes')['items'])>=2,'Two Kubernetes nodes required.')
    passed('Kubernetes authenticated; two or more Ready nodes.')

def prebuild_image():
    global LOCAL_IMAGE
    stage('Building and checking ERP container locally before chargeable provisioning...')
    LOCAL_IMAGE=CFG['project_id']+'-cloud-local:v19-'+STAMP
    run(['docker','build','--platform','linux/amd64','-f',TF/'Dockerfile.cloud','-t',LOCAL_IMAGE,ROOT],cwd=ROOT,label='docker_build',stream=True)
    run(['docker','run','--rm','--entrypoint','python',LOCAL_IMAGE,'-c','import django, psycopg, redis, celery, gunicorn; print(django.get_version()); assert django.VERSION[:2] == (5,2)'],label='image_imports')
    run(['docker','run','--rm','--entrypoint','python',LOCAL_IMAGE,'-m','pip','check'],label='image_pip_check')
    passed('Python 3.12 image and locked Django, PostgreSQL, Redis and Celery dependencies built and verified locally.')

def build_image():
    stage('Uploading the verified ERP Docker image to AWS ECR...')
    image=O['ecr_url']+':v19-'+STAMP
    require(LOCAL_IMAGE is not None,'Prebuilt cloud image missing.')
    run(['docker','tag',LOCAL_IMAGE,image],label='docker_tag')
    password=run(['aws','ecr','get-login-password'],sensitive=True)[0].strip()
    require(password,'ECR authentication token missing.')
    registry=O['ecr_url'].split('/')[0]
    run(['docker','login','--username','AWS','--password-stdin',registry],data=password+'\n',sensitive=True)
    try: run(['docker','push',image],label='docker_push',stream=True)
    finally: run(['docker','logout',registry],sensitive=True,ok=(0,1))
    details=aws('ecr','describe-images','--repository-name',O['ecr_name'],'--image-ids','imageTag='+image.rsplit(':',1)[1])['imageDetails'][0]
    digest=details['imageDigest']; require(re.fullmatch(r'sha256:[a-f0-9]{64}',digest),'Invalid ECR image digest.')
    passed('ERP image uploaded and independently verified in ECR.')
    return O['ecr_url']+'@'+digest

def meta(name,labels=None):
    return {'name':name,'namespace':ns(),**({'labels':labels} if labels else {})}
def env(role):
    return [{'name':k,'value':v} for k,v in {'DB_ROLE':role,'DB_HOST':O['db_host'],'REDIS_HOST':O['redis_host'],'CLOUD_ALLOWED_HOSTS':','.join(filter(None,[O['alb_dns'],O['application_domain']])),'CLOUD_HTTPS':str(O['https_enabled']).lower(),'CLOUD_DOMAIN':O['application_domain'],'DJANGO_SETTINGS_MODULE':'config.settings.cloud'}.items()]

def pod_spec(image,command,role,secret_name,keys,extra=None,web=False):
    # Explicit secret items: runtime web and Celery never see master/migrator/demo password.
    items=[{'key':k,'path':k} for k in keys]
    c={'name':'erp','image':image,'imagePullPolicy':'IfNotPresent','command':command,'env':env(role),'volumeMounts':[{'name':'secrets','mountPath':'/run/secrets','readOnly':True}],
       'resources':{'requests':{'cpu':'200m','memory':'192Mi'},'limits':{'cpu':'1000m','memory':'768Mi'}},
       'securityContext':{'allowPrivilegeEscalation':False,'capabilities':{'drop':['ALL']}}}
    if web:
        c.update(ports=[{'containerPort':8000}],readinessProbe={'httpGet':{'path':'/health/','port':8000},'periodSeconds':5,'timeoutSeconds':3,'failureThreshold':3},livenessProbe={'tcpSocket':{'port':8000},'periodSeconds':15,'initialDelaySeconds':10})
    p={'automountServiceAccountToken':False,'securityContext':{'runAsNonRoot':True,'runAsUser':10001,'runAsGroup':10001,'fsGroup':10001,'seccompProfile':{'type':'RuntimeDefault'}},'containers':[c],
       'volumes':[{'name':'secrets','secret':{'secretName':secret_name,'items':items,'defaultMode':288}}]}
    if extra: p.update(extra)
    return p

RUNTIME_KEYS=['db_runtime','redis_password','django_key']
MIGRATOR_KEYS=['db_migrator','redis_password','django_key','demo_password','master_username','master_password']
PROBE_KEYS=RUNTIME_KEYS+['demo_password']
def secret_obj(name,values): return {'apiVersion':'v1','kind':'Secret','metadata':meta(name),'type':'Opaque','data':{k:base64.b64encode(str(v).encode()).decode() for k,v in values.items()}}

def deploy_app(image):
    stage('Configuring database roles, application secrets and migrations...')
    kapply({'apiVersion':'v1','kind':'Namespace','metadata':{'name':ns()}})
    # Keep any old workloads stopped while synthetic initialisation/rotation runs.
    deployments=kn_json('get','deployments')['items']
    for dep in deployments:
        name=dep['metadata']['name']
        if name in ('web','worker','beat'): kn('scale','deployment',name,'--replicas=0')
    for name in ('web','worker','beat'):
        wait_for(lambda: not kn_json('get','pods','-l','app='+name)['items'],f'old {name} pods stop',seconds=180,interval=5)
    app=secrets_get(O['app_secret_arn']); master=secrets_get(O['db_master_secret_arn'])
    SECRET_VALUES.extend([str(v) for v in app.values()]+[master['password']])
    kapply(secret_obj('runtime',{k:app[k] for k in RUNTIME_KEYS}),sensitive=True)
    kapply(secret_obj('migration',{**{k:app[k] for k in MIGRATOR_KEYS if k in app},'master_username':master['username'],'master_password':master['password']}),sensitive=True)
    kapply(secret_obj('probe',{k:app[k] for k in PROBE_KEYS}),sensitive=True)
    kn('delete','job','bootstrap','--ignore-not-found=true','--wait=true')
    job={'apiVersion':'batch/v1','kind':'Job','metadata':meta('bootstrap'),'spec':{'backoffLimit':0,'activeDeadlineSeconds':900,'template':{'metadata':{'labels':{'app':'bootstrap'}},'spec':pod_spec(image,['python','-m','cloud_app.bootstrap'],'migrator','migration',MIGRATOR_KEYS,{'restartPolicy':'Never'})}}}
    kapply(job)
    try:
        kn('wait','--for=condition=complete','job/bootstrap','--timeout=900s',label='bootstrap_wait')
        kn('logs','job/bootstrap',label='bootstrap_log')
    except Blocked:
        # Bootstrap logs are local and contain no intentionally printed secrets.
        kn('logs','job/bootstrap',label='bootstrap_failure',ok=(0,1)); raise
    finally:
        # Master and migrator credentials should not persist in Kubernetes.
        kn('delete','secret','migration','--ignore-not-found=true',ok=(0,1),sensitive=True)
    passed('Real RDS roles, migrations and secured synthetic ERP demo accounts created.')
    stage('Deploying Django, Celery workers and scheduler on Kubernetes...')
    # Spread web pods across distinct worker nodes. Local NodePort traffic ensures
    # each ALB target can be independently verified as a real application replica.
    anti={'podAntiAffinity':{'requiredDuringSchedulingIgnoredDuringExecution':[{'labelSelector':{'matchLabels':{'app':'web'}},'topologyKey':'kubernetes.io/hostname'}]}}
    def deployment(name,cmd,replicas,web=False):
        spec=pod_spec(image,cmd,'runtime','runtime',RUNTIME_KEYS,{'affinity':anti} if web else None,web=web)
        obj={'apiVersion':'apps/v1','kind':'Deployment','metadata':meta(name),'spec':{'replicas':replicas,'selector':{'matchLabels':{'app':name}},'template':{'metadata':{'labels':{'app':name}},'spec':spec}}}
        # Required anti-affinity with two nodes means rolling surge can deadlock.
        obj['spec']['strategy']={'type':'RollingUpdate','rollingUpdate':{'maxSurge':0,'maxUnavailable':1}} if web else {'type':'Recreate'}
        return obj
    kapply({'apiVersion':'v1','kind':'Service','metadata':meta('web'),'spec':{'type':'NodePort','externalTrafficPolicy':'Local','selector':{'app':'web'},'ports':[{'port':8000,'targetPort':8000,'nodePort':30080}]}})
    kapply(deployment('web',['gunicorn','cloud_app.wsgi:application','--bind','0.0.0.0:8000','--workers','2','--threads','2','--timeout','60','--error-logfile','-'],2,True))
    kapply(deployment('worker',['celery','-A','config','worker','--concurrency=1','-l','INFO'],1))
    kapply(deployment('beat',['celery','-A','config','beat','--schedule','/tmp/celerybeat-schedule','--pidfile','/tmp/celerybeat.pid','-l','INFO'],1))
    for n in ('web','worker','beat'): kn('rollout','status','deployment/'+n,'--timeout=600s',label=n+'_rollout',stream=True)
    kapply({'apiVersion':'policy/v1','kind':'PodDisruptionBudget','metadata':meta('web'),'spec':{'minAvailable':1,'selector':{'matchLabels':{'app':'web'}}}})
    passed('Two Django replicas, one Celery worker and one scheduler running.')

def healthy_targets():
    targets=aws('elbv2','describe-target-health','--target-group-arn',O['target_group'])['TargetHealthDescriptions']
    return [t['Target']['Id'] for t in targets if t['TargetHealth']['State']=='healthy']
def health():
    req=urllib.request.Request('http://'+O['alb_dns']+'/health/',headers={'Connection':'close','User-Agent':'ERP-V19-verification'})
    with urllib.request.urlopen(req,timeout=12) as res:
        require(res.status==200 and json.loads(res.read())['status']=='ok','ERP health response not OK.')
        pod=res.headers.get('X-ERP-Pod'); require(pod,'Actual backend pod identifier missing.')
        return pod

def verify_lb():
    stage('Verifying load balancing and actual web response...')
    wait_for(lambda: len(healthy_targets())>=2,'two ALB healthy targets',seconds=600,interval=15)
    pods=set()
    for i in range(30):
        pods.add(health()); time.sleep(.4)
        if len(pods)>=2: break
    require(len(pods)>=2,'ALB requests did not reach two distinct real pods.')
    passed('ALB health checks passed and requests reached two real Django replicas: '+', '.join(sorted(pods)))
    return pods

def verify_app(image=None):
    stage('Testing PostgreSQL, Redis, Celery, tenant isolation and billing...')
    # Dedicated runtime-only test Job receives random demo password but no elevated role.
    if image is None: image=kn_json('get','deployment','web')['spec']['template']['spec']['containers'][0]['image']
    app=secrets_get(O['app_secret_arn']); SECRET_VALUES.extend(app.values())
    kapply(secret_obj('probe',{k:app[k] for k in PROBE_KEYS}),sensitive=True)
    kn('delete','job','runtime-probe','--ignore-not-found=true','--wait=true')
    job={'apiVersion':'batch/v1','kind':'Job','metadata':meta('runtime-probe'),'spec':{'backoffLimit':0,'activeDeadlineSeconds':600,'template':{'metadata':{'labels':{'app':'runtime-probe'}},'spec':pod_spec(image,['python','-m','cloud_app.probe'],'runtime','probe',PROBE_KEYS,{'restartPolicy':'Never'})}}}
    kapply(job)
    try:
        kn('wait','--for=condition=complete','job/runtime-probe','--timeout=600s',label='probe_wait')
        text=kn('logs','job/runtime-probe',label='runtime_probe')[0]
        require('PASS: V19 cloud application smoke completed' in text,'Final cloud smoke marker missing.')
        say(redact(text.rstrip()),'green')
        # Run existing isolated Beat probe with the actual remote broker/worker.
        kn('exec','deployment/worker','--','python','-m','CODES.beat_probe',label='celery_beat_probe',timeout=150)
    except Blocked:
        kn('logs','job/runtime-probe',label='runtime_probe_failure',ok=(0,1)); raise
    finally: kn('delete','secret','probe','--ignore-not-found=true',ok=(0,1),sensitive=True)
    passed('Cloud runtime and V18.4 billing integration checks passed; real Celery Beat task verified.')

def start_tunnel():
    # Binds only to loopback, never a public port. Traffic is encrypted/authenticated
    # by the EKS Kubernetes API. The tunnel exits when the launcher is closed.
    log=(EVIDENCE/'tunnel.txt').open('a',encoding='utf-8')
    proc=subprocess.Popen(['kubectl','--kubeconfig',str(KUBECONFIG),'-n',ns(),'port-forward','service/web','18000:8000','--address','127.0.0.1'],env=ENV,cwd=TF,stdout=log,stderr=subprocess.STDOUT)
    log.close()
    try:
        def ready():
            require(proc.poll() is None,'kubectl tunnel terminated; check port 18000.')
            with urllib.request.urlopen('http://127.0.0.1:18000/health/',timeout=3) as r: return r.status==200
        wait_for(ready,'local secure browser tunnel',seconds=30,interval=2)
        return proc
    except BaseException:
        proc.terminate(); proc.wait(timeout=10); raise

def http_login_test(base):
    # Real HTTP through TLS or authenticated loopback tunnel, not Django test client.
    app=secrets_get(O['app_secret_arn']); pw=app['demo_password']; SECRET_VALUES.append(pw)
    jar=http.cookiejar.CookieJar(); opener=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
    def req(path, data=None):
        h={'User-Agent':'ERP-V19-smoke'}
        if data is not None:
            h['Referer']=base+'/login/'; h['Origin']=base
        r=urllib.request.Request(base+path,data=urllib.parse.urlencode(data).encode() if data is not None else None,headers=h)
        try:
            with opener.open(r,timeout=30) as res: return res.status,res.read().decode()
        except urllib.error.HTTPError as e: return e.code,e.read().decode()
    require(req('/login/')[0]==200,'Cloud login page unavailable.')
    csrf=next((c.value for c in jar if c.name=='csrftoken'),None); require(csrf,'Cloud CSRF cookie missing.')
    status,body=req('/login/',{'username':'demo_ten001','password':pw,'csrfmiddlewaretoken':csrf})
    require(status==200 and 'Aster Industrial Systems' in body and 'Meridian Digital Solutions' not in body,'Actual HTTP tenant login/scope failed.')
    require(req('/owner/')[0]==403,'Ordinary tenant gained owner access over real HTTP.')
    passed('Real HTTP tenant login, scoped company directory and owner denial verified.')

def ha_test():
    stage('Testing application availability during replica failure...')
    before=kn_json('get','pods','-l','app=web')['items']; require(len(before)==2,'Expected two web pods.')
    victim=before[0]['metadata']['name']; survivor=before[1]['metadata']['name']
    # Planned maintenance: drain the specific ALB target before deleting one
    # replica, then re-register it in finally. This demonstrates availability
    # during graceful failover, not a claim of zero errors on abrupt failures.
    node_name=before[0]['spec']['nodeName']
    node=kube_json('get','node',node_name)
    instance=node['spec']['providerID'].rsplit('/',1)[1]
    require(instance in healthy_targets() and len(healthy_targets())>=2,'Both ALB targets must be healthy before maintenance.')
    target='Id='+instance+',Port=30080'
    aws('elbv2','deregister-targets','--target-group-arn',O['target_group'],'--targets',target)
    good=bad=0; seen=set()
    try:
        def drained():
            rows=aws('elbv2','describe-target-health','--target-group-arn',O['target_group'])['TargetHealthDescriptions']
            return not any(t['Target']['Id']==instance and t['TargetHealth']['State'] not in ('unused',) for t in rows) and len([t for t in rows if t['TargetHealth']['State']=='healthy'])>=1
        wait_for(drained,'ALB target drained and survivor healthy',seconds=180,interval=5)
        kn('delete','pod',victim,'--wait=false',label='delete_one_web_pod')
        deadline=time.monotonic()+30
        while time.monotonic()<deadline:
            try: seen.add(health()); good+=1
            except (Blocked,urllib.error.URLError,TimeoutError): bad+=1
            time.sleep(2)
        kn('rollout','status','deployment/web','--timeout=600s',label='web_recovery')
    finally:
        aws('elbv2','register-targets','--target-group-arn',O['target_group'],'--targets',target)
    wait_for(lambda: len(healthy_targets())>=2,'ALB targets recovered',seconds=300,interval=10)
    after=kn_json('get','pods','-l','app=web')['items']; names={p['metadata']['name'] for p in after}
    require(victim not in names and survivor in seen and good>0 and bad==0,'Planned replica failover test did not demonstrate uninterrupted sampled requests; see evidence.')
    passed(f'Graceful pod maintenance/recovery: {good} successful and {bad} failed sampled requests; replacement pod Ready.')
    # Actual EC2 instance termination is separately approved (only the V19 node).
    if yn('Run the optional real EC2 node replacement/failover test (can take several minutes and consume credits)?'):
        stage('Testing real EC2 node failure and Auto Scaling replacement...')
        instances=instance_info(); victim_id=instances[0]['InstanceId']
        say(f'Only V19 worker {victim_id} will be terminated; ASG desired capacity remains unchanged.')
        require(input('Type TERMINATE to approve this one demo EC2 worker replacement: ').strip()=='TERMINATE','Node replacement not approved.')
        aws('autoscaling','terminate-instance-in-auto-scaling-group','--instance-id',victim_id,'--no-should-decrement-desired-capacity')
        good=bad=0; deadline=time.monotonic()+900; replaced=False
        while time.monotonic()<deadline:
            try: health(); good+=1
            except (Blocked,urllib.error.URLError,TimeoutError): bad+=1
            try:
                now=instance_info()
                if victim_id not in {i['InstanceId'] for i in now} and len(healthy_targets())>=2:
                    replaced=True; break
            except Blocked: pass
            time.sleep(10)
        require(replaced,'EC2 replacement and two healthy targets not observed within the test window.')
        require(good>0 and bad==0,f'EC2 failover had {bad} failed sampled requests; not uninterrupted.')
        passed(f'Actual EC2 replacement and ALB recovery: {good} successful, {bad} failed sampled requests.')
    else: warn('BLOCKED/NOT RUN: real EC2 failure test declined; only pod failover validated.')

def access_details():
    stage('Saving actual AWS access details and evidence...')
    rows=[f'AWS region: {O["region"]}',f'Deployment timestamp: {dt.datetime.now().isoformat(timespec="seconds")}',f'VPC: {O["vpc_id"]}',f'EKS cluster: {O["cluster_name"]}',f'RDS PostgreSQL endpoint: {O["db_host"]}',f'Redis endpoint: {O["redis_host"]}',f'ALB DNS: {O["alb_dns"]}',f'ALB health URL: http://{O["alb_dns"]}/health/']
    for i in instance_info(): rows.extend([f'EC2 instance: {i["InstanceId"]}',f'Availability Zone: {i["Placement"]["AvailabilityZone"]}',f'EC2 public IPv4: {i.get("PublicIpAddress","Not assigned")}',f'EC2 private IPv4: {i.get("PrivateIpAddress","Not assigned")}'])
    if O['https_enabled']: rows.append('Application URL: https://'+O['application_domain']+'/')
    else: rows.extend(['Application URL: http://127.0.0.1:18000/ (authenticated Kubernetes tunnel required)','Public ALB permits health only until HTTPS is configured.','To reopen tunnel: Deploy_AWS.cmd tunnel'])
    rows.extend([f'Evidence folder: {EVIDENCE}','Credentials not recorded here. Use Deploy_AWS.cmd credentials.'])
    ACCESS.write_text('V19 AWS ACCESS DETAILS\n'+'='*60+'\n'+'\n'.join(rows)+'\n',encoding='utf-8')
    passed(f'AWS_Access_Details.txt saved: {ACCESS}')

def open_browser(url):
    if os.name=='nt':
        candidates=[Path(os.environ.get('PROGRAMFILES','C:/Program Files'))/'Google/Chrome/Application/chrome.exe',Path(os.environ.get('PROGRAMFILES(X86)','C:/Program Files (x86)'))/'Google/Chrome/Application/chrome.exe',Path(os.environ.get('LOCALAPPDATA',''))/'Google/Chrome/Application/chrome.exe']
        for c in candidates:
            if c.is_file(): subprocess.Popen([str(c),url]); return
    webbrowser.open(url)

def show_credentials():
    if not yn('Display cloud-only synthetic demo login password in this private console (not saved to evidence)?'): return
    app=secrets_get(O['app_secret_arn']); SECRET_VALUES.extend(app.values())
    say('Owner username: saas_owner'); say('Tenant username: demo_ten001 (also demo_ten002, demo_ten003)')
    say('Cloud demo password: '+app['demo_password'],'yellow')
    say('Do not share, screenshot or commit this password. Demo only.')

def browser_demo():
    stage('Opening the running cloud application...')
    if O['https_enabled']:
        url='https://'+O['application_domain']; http_login_test(url)
        open_browser(url+'/'); passed('HTTPS ERP URL opened in browser.'); show_credentials()
        return
    proc=start_tunnel()
    try:
        url='http://127.0.0.1:18000'; http_login_test(url)
        open_browser(url+'/'); passed('ERP running in AWS; opened via authenticated Kubernetes tunnel.'); show_credentials()
        say('Keep this CMD open for browser tunnel. AWS application remains running even after tunnel closes.')
        input('Press Enter when demonstration is finished (close local tunnel only): ')
    finally:
        proc.terminate()
        try: proc.wait(timeout=10)
        except subprocess.TimeoutExpired: proc.kill()

def verify_destroy(old):
    stage('Independently checking deletion and remaining chargeable resources...')
    state=tf('state','list',ok=(0,1),label='post_destroy_state')[0].strip(); require(not state,'Terraform state still contains resources.')
    # Verify by querying exact resources, not merely account-wide existence.
    name=old.get('project_id',CFG['project_id']); bucket=old.get('bucket',f'{name}-{CFG["account"]}-{CFG["aws_region"]}')
    checks=[]
    checks.append(('EKS',name not in aws('eks','list-clusters',sensitive=True)['clusters']))
    checks.append(('RDS',not any(x['DBInstanceIdentifier']==name for x in aws('rds','describe-db-instances',sensitive=True)['DBInstances'])))
    checks.append(('Redis',not any(x['ReplicationGroupId']==name for x in aws('elasticache','describe-replication-groups',sensitive=True)['ReplicationGroups'])))
    checks.append(('ALB',not any(x['LoadBalancerName']==name for x in aws('elbv2','describe-load-balancers',sensitive=True)['LoadBalancers'])))
    checks.append(('ECR',not any(x['repositoryName']==name for x in aws('ecr','describe-repositories',sensitive=True)['repositories'])))
    checks.append(('S3',not any(x['Name']==bucket for x in aws('s3api','list-buckets',sensitive=True)['Buckets'])))
    checks.append(('EC2',not any(i['State']['Name'] in ('pending','running','stopping','stopped','shutting-down') for r in aws('ec2','describe-instances','--filters',f'Name=tag:eks:cluster-name,Values={name}')['Reservations'] for i in r['Instances'])))
    checks.append(('VPC',not aws('ec2','describe-vpcs','--filters',f'Name=tag:Project,Values={name}')['Vpcs']))
    checks.append(('CloudWatch logs',not any(g['logGroupName']==f'/aws/eks/{name}/cluster' for g in aws('logs','describe-log-groups','--log-group-name-prefix',f'/aws/eks/{name}/cluster')['logGroups'])))
    checks.append(('CloudWatch alarms',not aws('cloudwatch','describe-alarms','--alarm-name-prefix',name+'-')['MetricAlarms']))
    checks.append(('IAM',not any(r['RoleName'] in (name+'-eks-node',name+'-eks-cluster') for r in aws('iam','list-roles',sensitive=True)['Roles'])))
    all_secrets=aws('secretsmanager','list-secrets',sensitive=True)['SecretList']
    checks.append(('Application and database secrets',not any(s['Name']==name+'/application' or (old.get('db_master_secret_arn') and s['ARN']==old['db_master_secret_arn']) for s in all_secrets)))
    for label,result in checks:
        (passed if result else warn)(label+(' absent' if result else ' STILL PRESENT'))
    require(all(v for _,v in checks),'One or more AWS resources still present; retry checks, do not assume billing stopped.')
    # Scan residual storage and IPv4 resources associated with project tags.
    volumes=aws('ec2','describe-volumes','--filters',f'Name=tag:Project,Values={name}')['Volumes']
    addresses=aws('ec2','describe-addresses','--filters',f'Name=tag:Project,Values={name}')['Addresses']
    snapshots=aws('rds','describe-db-snapshots','--snapshot-type','manual',sensitive=True)['DBSnapshots']
    auto=aws('rds','describe-db-instance-automated-backups',sensitive=True)['DBInstanceAutomatedBackups']
    cache_snapshots=aws('elasticache','describe-snapshots',sensitive=True)['Snapshots']
    require(not volumes and not addresses and not any(s.get('DBInstanceIdentifier')==name for s in snapshots+auto) and not any(s.get('ReplicationGroupId')==name for s in cache_snapshots),'Residual tagged volumes, addresses or database/cache snapshots require review.')
    ACCESS.unlink(missing_ok=True); KUBECONFIG.unlink(missing_ok=True)
    passed('Named V19 resources absent in independent AWS checks. Review billing for residual/out-of-band resources and delayed charges.')

def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('mode',nargs='?',default='deploy',choices=['deploy','plan','verify','destroy','credentials','tunnel']); mode=p.parse_args().mode
    say('='*60); say('      AWS CLOUD DEPLOYMENT - '+ROOT.name); say('='*60)
    if mode=='deploy' and not yn('Do you wish to deploy your project in AWS?'): raise Cancelled('Deployment declined; no resources changed.')
    expected=configure(mode)
    if mode=='deploy':
        preflight(expected); init_validate(); prebuild_image(); plan_apply(); outputs(); verify_infra(); connect_cluster(); image=build_image(); deploy_app(image); verify_lb(); verify_app(image); access_details(); ha_test(); access_details(); browser_demo()
        if yn('Do you wish to destroy the demo AWS infrastructure now?'):
            old=dict(O); plan_apply(destroy=True); verify_destroy(old)
        else: warn('AWS resources remain running and may incur charges. Run Deploy_AWS.cmd destroy when finished.')
    elif mode=='plan':
        preflight(expected); init_validate(); plan_apply(plan_only=True)
    elif mode=='destroy':
        check_existing(); init_validate()
        try: old=dict(outputs())
        except Blocked: old={}
        plan_apply(destroy=True); verify_destroy(old)
    else:
        check_existing(); outputs()
        if mode=='credentials': show_credentials()
        else:
            connect_cluster()
            if mode=='verify': verify_infra(); verify_lb(); verify_app(); access_details()
            else: browser_demo()
    record('GREEN: Requested operation completed; review NOT RUN and NOTICE lines for optional tests.')
    say(f'Evidence: {EVIDENCE}','green')

if __name__=='__main__':
    try: main()
    except Cancelled as e:
        say('CANCELLED: '+str(e),'yellow'); record('CANCELLED: '+str(e)); sys.exit(2)
    except (Blocked,ValueError,KeyError,OSError,KeyboardInterrupt) as e:
        say('RED/BLOCKED: '+redact(str(e)),'red'); record('RED/BLOCKED: '+redact(str(e)))
        say(f'Evidence: {EVIDENCE}'); say('If any resources were created, retain state and run Deploy_AWS.cmd destroy after review. Do not delete state or blindly retry.','yellow'); sys.exit(1)
