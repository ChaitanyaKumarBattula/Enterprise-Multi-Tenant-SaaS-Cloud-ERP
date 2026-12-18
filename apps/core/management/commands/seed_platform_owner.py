"""Local demonstration only. Never deploy this known password publicly."""
from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction
from apps.core.models import User, Membership
from apps.core.tenant_operations import operator_only

class Command(BaseCommand):
    @transaction.atomic
    def handle(self, *args, **kwargs):
        operator_only()
        user, created = User.objects.get_or_create(username='saas_owner', defaults={'is_staff':False, 'is_superuser':False})
        with connection.cursor() as cursor:
            cursor.execute('SELECT enabled FROM public.erp_platform_owner WHERE user_id=%s', [user.pk])
            existing = cursor.fetchone()
            if user.is_staff or user.is_superuser or Membership.objects.filter(user=user).exists():
                raise CommandError('Owner account must not be staff, superuser or tenant member')
            if created:
                user.set_password('abc@123')
                user.save(update_fields=['password'])
                cursor.execute('INSERT INTO public.erp_platform_owner(user_id) VALUES(%s)', [user.pk])
            elif existing is None:
                raise CommandError('Existing username collision; refusing to grant owner authority')
        self.stdout.write('Local platform owner provisioned or preserved; no tenant membership granted.')
