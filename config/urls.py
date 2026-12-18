from django.urls import path
from django.contrib.auth import views as auth_views
from apps.core import views
urlpatterns=[path('',views.home,name='foundation'),path('health/',views.health,name='health'),path('login/',auth_views.LoginView.as_view(template_name='login.html'),name='login'),path('logout/',auth_views.LogoutView.as_view(),name='logout'),path('companies/',views.companies,name='companies'),path('companies/<int:tenant_id>/switch/',views.switch_company,name='switch_company'),path('companies/<int:tenant_id>/',views.company_workspace,name='company_workspace'),path('companies/<int:tenant_id>/security/',views.security_audit,name='security_audit')]

from apps.core import employee_views
urlpatterns += [
    path('companies/<int:tenant_id>/employees/',employee_views.directory,name='employee_directory'),
    path('companies/<int:tenant_id>/employees/register/',employee_views.register,name='employee_register'),
    path('companies/<int:tenant_id>/employees/<int:employee_id>/',employee_views.detail,name='employee_detail'),
    path('companies/<int:tenant_id>/employees/<int:employee_id>/edit/',employee_views.register,name='employee_edit'),
    path('companies/<int:tenant_id>/employees/<int:employee_id>/submit/',employee_views.submit,name='employee_submit'),
]

from apps.core import workflow_views
urlpatterns += [path('companies/<int:tenant_id>/workflows/',workflow_views.dashboard,name='workflow_dashboard'),path('companies/<int:tenant_id>/workflows/<int:instance_id>/decision/',workflow_views.decide,name='workflow_decision')]

from apps.core import hr_views
urlpatterns += [path('companies/<int:tenant_id>/hr/',hr_views.dashboard,name='hr_dashboard'),path('companies/<int:tenant_id>/hr/<int:request_id>/decision/',hr_views.decide,name='hr_decision')]

from apps.core import crm_views
urlpatterns += [path('companies/<int:tenant_id>/crm/',crm_views.dashboard,name='crm_dashboard'),path('companies/<int:tenant_id>/crm/<str:kind>/<int:object_id>/transition/',crm_views.transition,name='crm_transition')]

from apps.core import inventory_views
urlpatterns += [path('companies/<int:tenant_id>/inventory/',inventory_views.dashboard,name='inventory_dashboard')]

from apps.core import finance_views, advanced_finance_views
urlpatterns += [path('companies/<int:tenant_id>/finance/advanced/',advanced_finance_views.dashboard,name='advanced_finance_dashboard')]
urlpatterns += [path('companies/<int:tenant_id>/finance/',finance_views.dashboard,name='finance_dashboard')]

from apps.core import procurement_views
urlpatterns += [path('companies/<int:tenant_id>/procurement/',procurement_views.dashboard,name='procurement_dashboard'),path('companies/<int:tenant_id>/procurement/<int:order_id>/decision/',procurement_views.decide,name='procurement_decision')]

from apps.core import sales_views
urlpatterns += [path('companies/<int:tenant_id>/sales/',sales_views.dashboard,name='sales_dashboard'),path('companies/<int:tenant_id>/sales/<int:order_id>/decision/',sales_views.decide,name='sales_decision')]

from apps.core import project_views
urlpatterns += [path('companies/<int:tenant_id>/projects/',project_views.dashboard,name='project_dashboard'),path('companies/<int:tenant_id>/projects/<int:task_id>/decision/',project_views.decide,name='project_decision')]

from apps.core import reporting_views
urlpatterns += [path('companies/<int:tenant_id>/reports/',reporting_views.dashboard,name='reporting_dashboard')]

from apps.core import owner_views
urlpatterns += [path('owner/', owner_views.directory, name='owner_directory')]
urlpatterns += [path('owner/onboard/',owner_views.onboard,name='owner_onboard')]
urlpatterns += [path('owner/company/<str:code>/',owner_views.control,name='owner_control')]

urlpatterns += [path('owner/audit/',owner_views.audit,name='owner_audit')]

from apps.core import billing_views
urlpatterns += [path('owner/plans/',billing_views.plans,name='owner_plans')]
urlpatterns += [path('owner/invoices/',billing_views.invoices,name='owner_invoices')]

urlpatterns += [path('signup/', views.company_signup, name='company_signup'),
                path('owner/health/', owner_views.system_health, name='owner_health')]
