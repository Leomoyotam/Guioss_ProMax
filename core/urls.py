from django.urls import path
from . import views

urlpatterns = [
    # Módulo de Acceso y Autenticación
    path('', views.vista_login, name='vista_login'),
    path('login-usuario/', views.login_usuario, name='login_usuario'),
    path('logout-usuario/', views.logout_usuario, name='logout_usuario'),
    path('registro/', views.vista_registro, name='vista_registro'),
    path('registrar-usuario/', views.registrar_usuario, name='registrar_usuario'),
    path('olvide-contrasena/', views.vista_olvide_contrasena, name='vista_olvide_contrasena'),
    path('restablecer-contrasena/<str:correo_b64>/', views.vista_restablecer_contrasena, name='vista_restablecer_contrasena'),
    
    #Módulo de Configuración de Auditoría
    path('configurar-auditoria/', views.vista_configurar_auditoria, name='vista_configurar_auditoria'),
    path('guardar-configurar-auditoria/', views.guardar_configurar_auditoria, name='guardar_configurar_auditoria'),

# Módulo de Gestión de Auditorías Múltiples (CRUD/Bypass)
    path('dashboard/', views.vista_dashboard, name='vista_dashboard'),
    path('mis-auditorias/', views.vista_seleccionar_auditoria, name='vista_seleccionar_auditoria'),
    path('activar-auditoria/<int:id_eval>/', views.activar_auditoria, name='activar_auditoria'),
    path('auditoria/borrar/<int:id_eval>/', views.borrar_auditoria, name='borrar_auditoria'),

#Módulo de Factores
    path('factores/', views.vista_factores, name='vista_factores'),
    path('factores/guardar/', views.guardar_factores_relevantes, name='guardar_factores_relevantes'),

#Modulo subfactores
    path('subfactores/', views.vista_cuestionario, name='vista_cuestionario'),
    path('procesar-evaluacion/', views.procesar_evaluacion_guios, name='procesar_evaluacion_guios'),

# Módulo de Resultados
    path('resultados/', views.vista_resultados, name='vista_resultados'),

#Exportar Reporte PDF
    path('resultados/pdf/', views.vista_pdf, name='vista_pdf'),
    #Administración de factores y subfactores
    path('administracion/', views.vista_administracion, name='vista_administracion'),
    path('administracion/cambiar-estado/', views.cambiar_estado_factor, name='cambiar_estado_factor'),
    path('administracion/guardar-factor/', views.crear_editar_factor, name='crear_editar_factor'),
]