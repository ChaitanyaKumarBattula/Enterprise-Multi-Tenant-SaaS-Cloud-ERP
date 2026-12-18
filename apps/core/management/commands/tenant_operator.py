from django.core.management.base import BaseCommand, CommandError
from django.core.exceptions import ValidationError
from django.db import transaction
from apps.core.models import User, TenantRegistration, Tenant, Membership, ModuleSetting
from apps.core.tenant_operations import register, review, provision, set_lifecycle, operator_only

DEMO=[('TEN001','Aster Industrial Systems','Manufacturing','Bengaluru',8,2),('TEN002','Meridian Digital Solutions','IT services','Hyderabad',6,1),('TEN003','Nova Retail Enterprises','Retail','Mumbai',7,2)]
DEPARTMENTS=['Administration','Finance','Human Resources','Sales','Operations','IT','Procurement','Quality']

class Command(BaseCommand):
    help='Trusted local operator only. No public registration endpoint or platform role engine yet.'
    def add_arguments(self,p):
        p.add_argument('action',choices=['seed-demo','register','review','provision','activate','suspend','reactivate'])
        p.add_argument('--code'); p.add_argument('--name'); p.add_argument('--industry'); p.add_argument('--email'); p.add_argument('--decision'); p.add_argument('--reason'); p.add_argument('--username'); p.add_argument('--city'); p.add_argument('--departments',nargs='+'); p.add_argument('--warehouses',type=int,default=1)
    @transaction.atomic
    def handle(self,*args,**o):
        operator_only(); action=o['action']; code=o['code']
        if action=='seed-demo':
            for code,name,industry,city,nd,nw in DEMO:
                username='demo_'+code.lower(); email=username+'@example.invalid'
                r=register(code,name,industry,email)
                user,created=User.objects.get_or_create(username=username,defaults={'email':email})
                if created: user.set_password('abc@123'); user.save(update_fields=['password'])
                elif user.email!=email or user.is_staff or user.is_superuser: raise CommandError('Unexpected demo identity collision')
                if r.status=='SUBMITTED': r=review(code,'UNDER_REVIEW','Synthetic demonstration')
                if r.status=='UNDER_REVIEW': r=review(code,'APPROVED','Synthetic demonstration')
                new_provision = r.status != 'PROVISIONED'
                t=provision(code,username,city,DEPARTMENTS[:nd],nw)
                if new_provision:
                    ModuleSetting.objects.filter(tenant=t).update(enabled=True)
                if new_provision and code=='TEN001':
                    Membership.objects.filter(tenant=t,user=user).update(role='ADMIN')
                if t.status=='CONFIGURING': t=set_lifecycle(code,'ACTIVATE','Synthetic demonstration')
                self.stdout.write(f'{code}: {t.status}')
            self.stdout.write(self.style.SUCCESS('Demo tenant setup complete; existing suspended tenants not reactivated.'))
            return
        if not code: raise CommandError('--code required')
        code=code.strip().upper()
        try:
            if action=='register':
                if not all(o[k] for k in ('name','industry','email')): raise CommandError('--name, --industry and --email required')
                result=register(code,o['name'],o['industry'],o['email'])
            elif action=='review': result=review(code,o['decision'],o['reason'] or '')
            elif action=='provision':
                if not all(o[k] for k in ('username','city','departments')): raise CommandError('--username, --city and --departments required')
                result=provision(code,o['username'],o['city'],o['departments'],o['warehouses'])
            else: result=set_lifecycle(code,action.upper(),o['reason'] or '')
        except (ValidationError,Tenant.DoesNotExist,TenantRegistration.DoesNotExist,User.DoesNotExist) as e: raise CommandError(str(e)) from e
        self.stdout.write(f'{code}: {result.status}')
