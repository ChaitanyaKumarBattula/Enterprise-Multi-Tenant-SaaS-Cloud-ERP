from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.db.models import F
from apps.core.models import Membership, User
from apps.core.tenant_operations import operator_only

class Command(BaseCommand):
    help='Trusted local database operator; not a web administrator endpoint.'
    def add_arguments(self,p):
        p.add_argument('action',choices=['set-role','revoke-sessions'])
        p.add_argument('--username'); p.add_argument('--tenant'); p.add_argument('--role',choices=['ADMIN','VIEWER','NONE'])
    @transaction.atomic
    def handle(self,*args,**o):
        operator_only()
        if not o['username']: raise CommandError('--username required')
        u=User.objects.select_for_update().get(username=o['username'])
        if o['action']=='revoke-sessions':
            User.objects.filter(pk=u.pk).update(session_epoch=F('session_epoch')+1)
            self.stdout.write('Existing account sessions invalidated'); return
        if not o['tenant'] or not o['role']: raise CommandError('--tenant and --role required')
        m=Membership.objects.select_for_update().get(user=u,tenant__code=o['tenant'])
        m.role=o['role']; m.save(update_fields=['role'])
        self.stdout.write('Role updated; effective on next request')
