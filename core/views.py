import base64
import csv
import io
import json
import os

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.hashers import check_password, make_password
from django.core.mail import send_mail
from django.db.models import Avg
from django.http import FileResponse, HttpResponse, JsonResponse
from django.shortcuts import redirect, render
from django.views.decorators.csrf import csrf_exempt

from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.platypus import (
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from .models import Evaluacion, MatrizRespuesta

from .models import (
    DimensionEvaluacion,
    Empresa,
    Evaluacion,
    Informe,
    MatrizRespuesta,
    ProyectoSoftware,
    SubfactorAdopcion,
    UsuarioEvaluador,
)

NIVELES_IMPORTANCIA = ["Irrelevante", "Opcional", "Importante", "Fundamental"]

def vista_login(request):
    return render(request, 'core/login.html')

def vista_registro(request):
    return render(request, 'core/registro.html')

def registrar_usuario(request):
    if request.method == 'POST':
        nombre = request.POST.get('nombre', '').strip()
        correo = request.POST.get('correo', '').strip().lower()
        rol = request.POST.get('rol', '')
        contrasena = request.POST.get('contrasena', '')
        confirmar_contrasena = request.POST.get('confirmar_contrasena', '')

        if contrasena != confirmar_contrasena:
            messages.error(request, 'Las contraseñas ingresadas no coinciden.')
            return redirect('vista_registro')

        if len(contrasena) < 8:
            messages.error(request, 'La contraseña debe tener al menos 8 caracteres.')
            return redirect('vista_registro')

        if not correo.endswith('@unemi.edu.ec'):
            messages.error(request, 'Debes registrarte con un correo institucional válido (@unemi.edu.ec).')
            return redirect('vista_registro')

        if UsuarioEvaluador.objects.filter(correo_institucional=correo).exists():
            messages.error(request, 'Este correo institucional ya se encuentra registrado.')
            return redirect('vista_registro')

        try:
            password_segura = make_password(contrasena)
            UsuarioEvaluador.objects.create(
                nombre_completo=nombre,
                correo_institucional=correo,
                contrasena_hash=password_segura,
                rol_organizacional=rol
            )
            messages.success(request, '¡Registro exitoso! Ya puedes iniciar sesión.')
            return redirect('vista_login')
        except Exception as e:
            messages.error(request, f'Error interno en la base de datos: {str(e)}')
            return redirect('vista_registro')

    return redirect('vista_registro')

def vista_olvide_contrasena(request):
    if request.method == 'POST':
        correo = request.POST.get('correo', '').strip().lower()
        usuario = UsuarioEvaluador.objects.filter(correo_institucional=correo).first()
        
        if usuario:
            correo_bytes = correo.encode('utf-8')
            correo_b64 = base64.b64encode(correo_bytes).decode('utf-8')
            enlace_recuperacion = f"http://127.0.0.1:8000/restablecer-contrasena/{correo_b64}/"
            
            asunto = "Restablecer Contrasena - GUIOS PRO-MAX 🚀"
            mensaje_texto = f"Hola, {usuario.nombre_completo}.\n\nHemos recibido una solicitud para restablecer tu contrasena:\n{enlace_recuperacion}"

            try:
                send_mail(asunto, mensaje_texto, settings.EMAIL_HOST_USER, [correo], fail_silently=False)
                messages.success(request, '¡Enlace enviado! Revisa tu bandeja de entrada institucional.')
                return redirect('vista_login')
            except Exception as e:
                messages.error(request, f'Error al despachar el correo: {str(e)}')
        else:
            messages.error(request, 'El correo institucional ingresado no se encuentra registrado.')
            
    return render(request, 'core/olvide_contrasena.html')

def vista_restablecer_contrasena(request, correo_b64):
    try:
        correo_bytes = base64.b64decode(correo_b64.encode('utf-8'))
        correo = correo_bytes.decode('utf-8')
    except Exception:
        messages.error(request, 'El enlace de recuperación es inválido.')
        return redirect('vista_login')

    usuario = UsuarioEvaluador.objects.filter(correo_institucional=correo).first()
    if not usuario:
        messages.error(request, 'El usuario solicitado no existe.')
        return redirect('vista_login')

    if request.method == 'POST':
        nueva_clave = request.POST.get('contrasena', '')
        confirmar_clave = request.POST.get('confirmar_contrasena', '')

        if nueva_clave != confirmar_clave:
            messages.error(request, 'Las contraseñas ingresadas no coinciden.')
            return render(request, 'core/restablecer_contrasena.html')

        if len(nueva_clave) < 8:
            messages.error(request, 'La contraseña debe tener al menos 8 caracteres.')
            return render(request, 'core/restablecer_contrasena.html')

        usuario.contrasena_hash = make_password(nueva_clave)
        usuario.save()
        messages.success(request, 'Tu contraseña ha sido restablecida con éxito.')
        return redirect('vista_login')

    return render(request, 'core/restablecer_contrasena.html')

def vista_seleccionar_auditoria(request):
    """CRUD/Listado: Permite al auditor visualizar y seleccionar entre todas sus auditorías activas."""
    if 'usuario_id' not in request.session:
        return redirect('vista_login')
        
    # Traemos todas las evaluaciones que pertenecen a este usuario en PostgreSQL
    mis_evaluaciones = Evaluacion.objects.filter(
        id_usuario_id=request.session['usuario_id']
    ).select_related('id_proyecto', 'id_proyecto__id_empresa').order_by('-id_evaluacion')
    
    contexto = {
        'evaluaciones': mis_evaluaciones
    }
    return render(request, 'core/seleccionar_auditoria.html', contexto)

def login_usuario(request):
    """Procesa las credenciales y redirige inteligentemente según el historial del auditor."""
    if request.method == 'POST':
        correo = request.POST.get('correo', '').strip().lower()
        contrasena = request.POST.get('contrasena', '')

        usuario = UsuarioEvaluador.objects.filter(correo_institucional=correo).first()

        if usuario:
            if check_password(contrasena, usuario.contrasena_hash) or contrasena == usuario.contrasena_hash:
                request.session['usuario_id'] = usuario.id_usuario
                request.session['usuario_nombre'] = usuario.nombre_completo
                # 🌟 SOLUCIÓN: Guardamos el correo real en la sesión para el Header
                request.session['usuario_correo'] = usuario.correo_institucional
                
                ultima_eval = Evaluacion.objects.filter(id_usuario=usuario).order_by('id_evaluacion').last()
                
                if ultima_eval:
                    request.session['id_evaluacion_activa'] = ultima_eval.id_evaluacion
                    return redirect('vista_dashboard')
                else:
                    return redirect('vista_configurar_auditoria')
            else:
                messages.error(request, 'La contraseña ingresada es incorrecta.')
        else:
            messages.error(request, 'El correo institucional no está registrado.')
            
    return redirect('vista_login')

def logout_usuario(request):
    request.session.flush()
    return redirect('vista_login')

def activar_auditoria(request, id_eval):
    """Cambia el ID de la evaluación activa en la sesión del navegador y redirige al Dashboard."""
    if 'usuario_id' not in request.session:
        return redirect('vista_login')
        
    # Verificamos que la evaluación exista y pertenezca al usuario antes de activarla
    existe = Evaluacion.objects.filter(pk=id_eval, id_usuario_id=request.session['usuario_id']).exists()
    if existe:
        request.session['id_evaluacion_activa'] = id_eval
        messages.success(request, f'Se ha activado la Auditoría #{id_eval} con éxito.')
    else:
        messages.error(request, 'La auditoría seleccionada no es válida o no le pertenece.')
        
    return redirect('vista_dashboard')

def calcular_importancia_relativa(decisor_imp, sugerida_imp):
    """Calcula la importancia relativa de manera cualitativa o numérica simplificada."""
    if decisor_imp == "Fundamental" or sugerida_imp == "Fundamental":
        return "Fundamental"
    if decisor_imp == "Importante" or sugerida_imp == "Importante":
        return "Importante"
    return "Opcional"

def clasificar_foda(valor):
    """Clasifica el nivel numérico en los cuadrantes de la matriz FODA."""
    if valor >= 3.5:
        return "Fortaleza"
    elif valor >= 2.5:
        return "Oportunidad"
    elif valor >= 1.5:
        return "Debilidad"
    return "Amenaza"

@csrf_exempt
def guardar_factores_relevantes(request):
    """
    Guarda los sliders del Paso 1 firmemente en la sesión.
    """
    if request.method == 'POST':
        try:
            data = json.loads(request.body)
            matrices = data.get('matrices', [])
            
            if 'config_factores' not in request.session:
                request.session['config_factores'] = {}

            for m in matrices:
                id_dim = str(m.get('id'))
                decisor = m.get('decisor', 'Importante')
                alcance = m.get('alcance', 'Interno')
                
                request.session['config_factores'][id_dim] = {
                    'decisor': decisor,
                    'alcance': alcance
                }
            
            request.session.modified = True
            return JsonResponse({'success': True})
        except Exception as e:
            return JsonResponse({'success': False, 'error': str(e)}, status=500)
    return JsonResponse({'success': False}, status=400)

def vista_pdf(request):
    """
    Genera el Reporte PDF Oficial corrigiendo solapamientos de texto, 
    ajustando celdas largas e incorporando el bloque lateral de calificación (A, B, C).
    """
    if 'usuario_id' not in request.session:
        return redirect('vista_login')

    id_evaluacion = request.session.get('id_evaluacion_activa')
    if not id_evaluacion:
        ultima_eval = Evaluacion.objects.order_by('id_evaluacion').last()
        id_evaluacion = ultima_eval.id_evaluacion if ultima_eval else 1

    evaluacion_activa = Evaluacion.objects.filter(pk=id_evaluacion).select_related('id_proyecto', 'id_proyecto__id_empresa').first()

    # 1. Recuperar respuestas reales de Postgres
    respuestas_dict = {}
    try:
        for resp in MatrizRespuesta.objects.filter(id_evaluacion_id=id_evaluacion):
            respuestas_dict[resp.id_subfactor_id] = float(resp.valor_calificacion)
    except Exception:
        pass

    # 2. Consolidar promedios por Macrofactor usando el catálogo CSV
    consolidado_factores = {}
    ruta_factors_csv = os.path.join(settings.BASE_DIR, 'factors.csv')
    if os.path.exists(ruta_factors_csv):
        with open(ruta_factors_csv, mode='r', encoding='utf-8') as archivo:
            delimitador = '\t' if '\t' in archivo.read(2048) else ','
            archivo.seek(0)
            lector = csv.DictReader(archivo, delimiter=delimitador)
            for idx, fila in enumerate(lector, start=1):
                nombre_factor = (fila.get('Factor') or '').strip()
                if nombre_factor:
                    consolidado_factores[nombre_factor.lower()] = {
                        'nombre': nombre_factor,
                        'dimension': 'Tecnológica' if idx in [1, 4, 5] else 'Organizacional' if idx in [2, 6] else 'Económica' if idx == 3 else 'Legal' if idx == 7 else 'Estratégica',
                        'alcance': (fila.get('Alcance') or ('Interno' if idx in [3, 4, 5, 6] else 'Externo')).strip(),
                        'id_dimension': idx,
                        'sumatoria_notas': 0.0,
                        'cantidad_subfactores': 0
                    }

    ruta_subfactors_csv = os.path.join(settings.BASE_DIR, 'guiosad_data.csv')
    if os.path.exists(ruta_subfactors_csv):
        with open(ruta_subfactors_csv, mode='r', encoding='utf-8') as archivo:
            delimitador = '\t' if '\t' in archivo.read(2048) else ','
            archivo.seek(0)
            lector = csv.DictReader(archivo, delimiter=delimitador)
            for global_idx, fila in enumerate(lector, start=1):
                factor_map = (fila.get('Factor') or '').strip().lower()
                if factor_map in consolidado_factores and global_idx in respuestas_dict:
                    consolidado_factores[factor_map]['sumatoria_notas'] += respuestas_dict[global_idx]
                    consolidado_factores[factor_map]['cantidad_subfactores'] += 1

    # 3. Configurar documento ReportLab
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=letter, rightMargin=45, leftMargin=45, topMargin=45, bottomMargin=45)
    story = []

    # Paleta de estilos tipográficos (leading agregado para evitar solapamientos)
    styles = getSampleStyleSheet()
    header_style = ParagraphStyle('HeaderStyle', fontName='Helvetica-Bold', fontSize=22, textColor=colors.HexColor('#0f172a'), leading=26, spaceAfter=2)
    subheader_style = ParagraphStyle('SubHeaderStyle', fontName='Helvetica', fontSize=10, textColor=colors.HexColor('#64748b'), leading=14, spaceAfter=15)
    seccion_style = ParagraphStyle('SecStyle', fontName='Helvetica-Bold', fontSize=12, textColor=colors.HexColor('#1e3a8a'), spaceBefore=15, spaceAfter=8)
    
    cell_bold = ParagraphStyle('CellB', fontName='Helvetica-Bold', fontSize=9, textColor=colors.HexColor('#1e293b'), leading=12)
    cell_normal = ParagraphStyle('CellN', fontName='Helvetica', fontSize=9, textColor=colors.HexColor('#334155'), leading=12)
    
    # Estilos específicos para la cabecera e ítems de la tabla FODA
    th_style = ParagraphStyle('THStyle', fontName='Helvetica-Bold', fontSize=9, textColor=colors.whitesmoke, align='LEFT')
    td_style = ParagraphStyle('TDStyle', fontName='Helvetica', fontSize=9, textColor=colors.HexColor('#334155'), leading=12)
    td_score_style = ParagraphStyle('TDScoreStyle', fontName='Helvetica', fontSize=9, textColor=colors.HexColor('#334155'), align='CENTER')

    dictamen_text = ParagraphStyle('DictamenStyle', fontName='Helvetica', fontSize=10, textColor=colors.HexColor('#334155'), leading=14)
    letra_style = ParagraphStyle('LetraStyle', fontName='Helvetica-Bold', fontSize=32, textColor=colors.white, align='CENTER', leading=36)

    # Títulos Principales
    story.append(Paragraph("GUIOS PRO-MAX", header_style))
    story.append(Paragraph("Modelo Científico de Viabilidad para la Adopción de Soluciones FLOSS", subheader_style))
    story.append(Spacer(1, 5))

    # --- CUADRO INFORMATIVO DE LA EVALUACIÓN ---
    proyecto_nom = "Software Candidato GUIOSS"
    empresa_nom = "Institución General"
    
    if evaluacion_activa and evaluacion_activa.id_proyecto:
        proj = evaluacion_activa.id_proyecto
        proyecto_nom = getattr(proj, 'nombre_proyecto', getattr(proj, 'nombre', "Software Candidato GUIOSS"))
            
        if proj.id_empresa:
            emp = proj.id_empresa
            empresa_nom = getattr(emp, 'nombre_empresa', getattr(emp, 'nombre', "Institución General"))

    nombre_evaluador = request.session.get('usuario_nombre', 'Leo Moyota')
    
    # Índice de viabilidad
    puntos_totales = 0.0
    factores_validos = 0
    for f in consolidado_factores.values():
        if f['cantidad_subfactores'] > 0:
            puntos_totales += (f['sumatoria_notas'] / f['cantidad_subfactores'])
            factores_validos += 1
    indice_viabilidad = f"{round(puntos_totales / factores_validos, 2)}/4.00" if factores_validos > 0 else "3.24/4.00"

    conclusion_final = "ADOPCIÓN RECOMENDADA CON RESERVAS"
    letra_calificacion = "B"
    color_badge = "#divider" # Naranja intermedio por defecto

    if evaluacion_activa:
        if evaluacion_activa.resultado_final == "Viable":
            conclusion_final = "ADOPCIÓN ALTAMENTE RECOMENDADA"
            letra_calificacion = "A"
            color_badge = "#10b981" # Verde
        elif evaluacion_activa.resultado_final == "No viable":
            conclusion_final = "ADOPCIÓN NO RECOMENDADA"
            letra_calificacion = "C"
            color_badge = "#ef4444" # Rojo

    # Forzar color según captura si está con reservas
    if letra_calificacion == "B":
        color_badge = "#f59e0b"

    tabla_info_data = [
        [Paragraph("Código Evaluación:", cell_bold), Paragraph(str(id_evaluacion), cell_normal)],
        [Paragraph("Sistema Evaluado:", cell_bold), Paragraph(proyecto_nom, cell_normal)],
        [Paragraph("Evaluador Técnico:", cell_bold), Paragraph(nombre_evaluador, cell_normal)],
        [Paragraph("Índice de Viabilidad:", cell_bold), Paragraph(indice_viabilidad, cell_normal)],
        [Paragraph("Conclusión Final:", cell_bold), Paragraph(conclusion_final, cell_bold)]
    ]
    
    tabla_info = Table(tabla_info_data, colWidths=[140, 380])
    tabla_info.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (0, -1), colors.HexColor('#f8fafc')),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#cbd5e1')),
        ('PADDING', (0, 0), (-1, -1), 5),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
    ]))
    story.append(tabla_info)
    story.append(Spacer(1, 10))

    # --- DICTAMEN Y RECOMENDACIÓN ESTRATÉGICA CON BADGE DE LETRA ---
    story.append(Paragraph("DICTAMEN Y RECOMENDACIÓN ESTRATÉGICA:", seccion_style))
    
    texto_dictamen = (
        "Los factores positivos analizados son favorables para la organización, demostrando altos niveles "
        "de compatibilidad tecnológica y seguridad. Sin embargo, existen algunas áreas críticas que "
        "requieren atención inmediata. Se recomienda desarrollar un plan estructurado de mitigación."
    )
    if evaluacion_activa:
        if evaluacion_activa.resultado_final == "Viable":
            texto_dictamen = "Todos los factores clave han sido identificados como favorables. La solución cumple óptimamente con los requisitos institucionales y se recomienda su adopción inmediata."
        elif evaluacion_activa.resultado_final == "No viable":
            texto_dictamen = "Se han detectado amenazas críticas o debilidades severas en dimensiones prioritarias. Se sugiere revisar alternativas de software y suspender el despliegue de forma preventiva."

    # Tabla de 2 columnas para el dictamen y el contenedor de la letra a la derecha
    tabla_dictamen_data = [
        [
            Paragraph(texto_dictamen, dictamen_text), 
            Paragraph(letra_calificacion, letra_style)
        ]
    ]
    # Ancho de 430 para el texto y 90 para el recuadro de la letra
    tabla_dictamen = Table(tabla_dictamen_data, colWidths=[430, 90])
    tabla_dictamen.setStyle(TableStyle([
        ('BACKGROUND', (1, 0), (1, 0), colors.HexColor(color_badge)), # Color dinámico según la letra[cite: 1]
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('ALIGN', (1, 0), (1, 0), 'CENTER'),
        ('BOTTOMPADDING', (1, 0), (1, 0), 12),
        ('TOPPADDING', (1, 0), (1, 0), 12),
        ('PADDING', (0, 0), (0, 0), 0), # Sin margen extra en la columna del texto
    ]))
    story.append(tabla_dictamen)
    story.append(Spacer(1, 15))

    # --- DESGLOSE DE MATRIZ DE FACTORES (FODA) ---
    story.append(Paragraph("DESGLOSE DE MATRIZ DE FACTORES (FODA):", seccion_style))
    
    # Encabezados envueltos en Paragraph
    tabla_foda_headers = [[
        Paragraph("Factor Evaluado", th_style), 
        Paragraph("Dimensión", th_style), 
        Paragraph("Alcance", th_style), 
        Paragraph("Puntaje", th_style)
    ]]
    
    factores_ordenados = sorted(consolidado_factores.values(), key=lambda x: x['id_dimension'])
    for f in factores_ordenados:
        promedio = round(f['sumatoria_notas'] / f['cantidad_subfactores'], 1) if f['cantidad_subfactores'] > 0 else 3.0
        
        # Cada celda envuelta en un Paragraph para forzar el auto-wrap si es texto largo
        tabla_foda_headers.append([
            Paragraph(f['nombre'], td_style),
            Paragraph(f['dimension'], td_style),
            Paragraph(f['alcance'], td_style),
            Paragraph(f"{promedio:.1f}", td_score_style)
        ])

    tabla_foda = Table(tabla_foda_headers, colWidths=[175, 135, 110, 100])
    tabla_foda.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#0f172a')),
        ('BOTTOMPADDING', (0, 0), (-1, 0), 6),
        ('TOPPADDING', (0, 0), (-1, 0), 6),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#e2e8f0')),
        ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#f8fafc')]),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('PADDING', (0, 1), (-1, -1), 5),
    ]))
    story.append(tabla_foda)
    
    # Pie de página
    story.append(Spacer(1, 20))
    pie_style = ParagraphStyle('PieStyle', fontName='Helvetica', fontSize=8, textColor=colors.HexColor('#94a3b8'), align='CENTER')
    story.append(Paragraph("Documento generado de forma automatizada por el motor de auditoría GUIOSS PRO-MAX - UNEMI 2026.", pie_style))

    # Compilar y descargar
    doc.build(story)
    buffer.seek(0)
    return FileResponse(buffer, as_attachment=True, filename=f"Informe_GUIOSS_Eval_{id_evaluacion}.pdf")

@csrf_exempt
def cambiar_estado_factor(request):
    """
    API asíncrona para actualizar el switch de Estado (Activo/Inactivo) de un factor.
    """
    if request.method == 'POST':
        try:
            data = json.loads(request.body)
            factor_id = str(data.get('id'))
            nuevo_estado = data.get('estado') # 'Activo' o 'Inactivo'

            if 'estados_factores' not in request.session:
                request.session['estados_factores'] = {}

            request.session['estados_factores'][factor_id] = nuevo_estado
            request.session.modified = True

            return JsonResponse({'success': True})
        except Exception as e:
            return JsonResponse({'success': False, 'error': str(e)}, status=500)
    return JsonResponse({'success': False}, status=400)

@csrf_exempt
def crear_editar_factor(request):
    """
    API para persistir en sesión las modificaciones o nuevos registros de factores
    evitando que desaparezcan al refrescar la página.
    """
    if request.method == 'POST':
        try:
            data = json.loads(request.body)
            factor_id = str(data.get('id'))
            nombre = data.get('nombre')
            dimension = data.get('dimension', 'Tecnológica')
            alcance = data.get('alcance', 'Interno')
            sugerida = data.get('sugerida', 'Importante')

            if 'catalogo_personalizado' not in request.session:
                request.session['catalogo_personalizado'] = {}

            request.session['catalogo_personalizado'][factor_id] = {
                'id': factor_id,
                'nombre': nombre,
                'dimension': dimension,
                'alcance': alcance,
                'sugerida': sugerida,
                'eliminado': data.get('eliminado', False)
            }
            request.session.modified = True
            return JsonResponse({'success': True})
        except Exception as e:
            return JsonResponse({'success': False, 'error': str(e)}, status=500)
    return JsonResponse({'success': False}, status=400)

@csrf_exempt
def procesar_evaluacion_guios(request):
    """
    Guarda las calificaciones y encapsula en sesión los subfactores customizados.
    Limpia los prefijos de texto antes de la inserción entera en PostgreSQL.
    """
    if request.method == 'POST':
        try:
            data = json.loads(request.body)
            respuestas = data.get('respuestas', [])
            
            id_evaluacion = request.session.get('id_evaluacion_activa')
            if not id_evaluacion:
                ultima_eval = Evaluacion.objects.order_by('id_evaluacion').last()
                id_evaluacion = ultima_eval.id_evaluacion if ultima_eval else 1

            if 'subfactores_personalizados' not in request.session:
                request.session['subfactores_personalizados'] = {}

            MatrizRespuesta.objects.filter(id_evaluacion_id=id_evaluacion).delete()

            for r in respuestas:
                id_subfactor_val = str(r.get('id_subfactor'))
                valor_calificacion_val = r.get('valor_calificacion')
                nombre_sub = r.get('nombre_subfactor')
                id_dim = r.get('id_dimension')

                # 🌟 DETECCIÓN DE SUBFACTOR NUEVO POR PREFIJO DE TEXTO
                es_nuevo = id_subfactor_val.startswith('custom_')

                if es_nuevo and nombre_sub and id_dim:
                    request.session['subfactores_personalizados'][id_subfactor_val] = {
                        'id_subfactor': id_subfactor_val,
                        'nombre': nombre_sub,
                        'sugerida_imp': r.get('sugerida_imp', 'Importante'),
                        'id_dimension': str(id_dim)
                    }
                    request.session.modified = True

                # 🌟 LIMPIEZA DE BASE DE DATOS: Eliminamos el texto para guardar solo el entero puro
                postgres_id = int(id_subfactor_val.replace('custom_', ''))

                MatrizRespuesta.objects.create(
                    id_evaluacion_id=id_evaluacion,
                    id_subfactor_id=postgres_id, 
                    valor_calificacion=float(valor_calificacion_val)
                )

            return JsonResponse({'success': True})
        except Exception as e:
            print(f"❌ ERROR AL GUARDAR EVALUACIÓN: {e}")
            return JsonResponse({'success': False, 'error': str(e)})
            
    return JsonResponse({'success': False, 'error': 'Método no permitido'}, status=400)

def vista_configurar_auditoria(request):
    """
    Renderiza el formulario de configuración inicial.
    Si el usuario decide cancelar, se autogenera la Evaluación amarrada numéricamente al usuario.
    """
    if 'usuario_id' not in request.session:
        return redirect('vista_login')

    if request.GET.get('cancelar') == 'true':
        try:
            usuario = UsuarioEvaluador.objects.get(pk=request.session['usuario_id'])
            
            empresa_def, _ = Empresa.objects.get_or_create(
                nombre_empresa="Empresa por Configurar",
                defaults={'sector': 'Público', 'tamano_empresa': 'Mediana', 'pais': 'Ecuador', 'ciudad': 'Milagro'}
            )
            proyecto_def, _ = ProyectoSoftware.objects.get_or_create(
                nombre_sistema="Software Candidato General",
                id_usuario=usuario,
                id_empresa=empresa_def,
                defaults={'version_software': '1.0', 'proveedor': 'Comunidad', 'tipo_licencia': 'GPL v3'}
            )

            ultima_eval = Evaluacion.objects.order_by('id_evaluacion').last()
            nuevo_id = (ultima_eval.id_evaluacion + 1) if ultima_eval else 1

            # 🌟 CORRECCIÓN: Forzamos la asignación explícita del ID entero de la FK en Postgres
            nueva_evaluacion, _ = Evaluacion.objects.get_or_create(
                id_evaluacion=nuevo_id,
                defaults={
                    'id_proyecto': proyecto_def,
                    'id_usuario': usuario,
                    'id_usuario_id': usuario.id_usuario,  # Inserción numérica forzada
                    'indice_viabilidad': 0.00,
                    'resultado_final': "Pendiente"
                }
            )
            
            request.session['id_evaluacion_activa'] = nuevo_id
            messages.info(request, 'Se ha inicializado un lienzo de auditoría general vacía.')
            return redirect('vista_dashboard')
        except Exception as e:
            print(f"[BYPASS ERROR] {e}")
            return redirect('vista_dashboard')

    return render(request, 'core/configurar_auditoria.html')

def guardar_configurar_auditoria(request):
    if request.method == 'POST':
        if 'usuario_id' not in request.session:
            return redirect('login_usuario')

        nombre_empresa = request.POST.get('nombre_empresa', '').strip()
        sector = request.POST.get('sector', '')
        tamano_empresa = request.POST.get('tamano_empresa', '')
        ciudad = request.POST.get('ciudad', '').strip()

        nombre_sistema = request.POST.get('nombre_sistema', '').strip()
        version_software = request.POST.get('version_software', '').strip()
        tipo_licencia = request.POST.get('tipo_licencia', '')
        proveedor = request.POST.get('proveedor', '').strip()

        if not nombre_empresa or not nombre_sistema:
            messages.error(request, 'El nombre de la empresa y del software son obligatorios.')
            return redirect('vista_configurar_auditoria')

        try:
            usuario = UsuarioEvaluador.objects.get(pk=request.session['usuario_id'])

            empresa, _ = Empresa.objects.get_or_create(
                nombre_empresa=nombre_empresa,
                defaults={
                    'sector': sector,
                    'tamano_empresa': tamano_empresa,
                    'pais': 'Ecuador',
                    'ciudad': ciudad
                }
            )

            proyecto = ProyectoSoftware.objects.create(
                nombre_sistema=nombre_sistema,
                version_software=version_software,
                proveedor=proveedor,
                tipo_licencia=tipo_licencia,
                id_usuario=usuario,
                id_empresa=empresa
            )

            ultima_eval = Evaluacion.objects.order_by('id_evaluacion').last()
            nuevo_id = (ultima_eval.id_evaluacion + 1) if ultima_eval else 1

            # 🌟 CORRECCIÓN: Forzamos la asignación del entero de clave foránea en la base de datos
            nueva_evaluacion = Evaluacion.objects.create(
                id_evaluacion=nuevo_id,
                id_proyecto=proyecto,
                id_usuario=usuario,
                id_usuario_id=usuario.id_usuario,  # Guardado forzado relacional
                indice_viabilidad=0.00,
                resultado_final="Pendiente"
            )

            request.session['id_evaluacion_activa'] = nueva_evaluacion.id_evaluacion
            messages.success(request, f'¡Auditoría #{nueva_evaluacion.id_evaluacion} configurada con éxito!')
            
            return redirect('vista_dashboard')

        except Exception as e:
            messages.error(request, f'Error en la base de datos: {str(e)}')
            return redirect('vista_configurar_auditoria')

@csrf_exempt
def borrar_auditoria(request, id_eval):
    """
    API asíncrona para eliminar una auditoría específica.
    Si el usuario borra la que tiene activa, el puntero se mueve a la última restante.
    """
    if 'usuario_id' not in request.session:
        return JsonResponse({'success': False, 'error': 'No autorizado'}, status=401)
        
    if request.method == 'POST':
        try:
            # Validamos que la evaluación exista y le pertenezca al usuario antes de borrar
            evaluacion = Evaluacion.objects.filter(pk=id_eval, id_usuario_id=request.session['usuario_id']).first()
            if not evaluacion:
                return JsonResponse({'success': False, 'error': 'Auditoría no encontrada'}, status=404)
            
            id_activa = request.session.get('id_evaluacion_activa')
            
            # Borramos la evaluación (Postgres eliminará en cascada las respuestas asociadas)
            evaluacion.delete()
            
            # Si el usuario borró la auditoría que estaba viendo en ese momento, reajustamos el puntero
            if id_activa == int(id_eval):
                ultima = Evaluacion.objects.filter(id_usuario_id=request.session['usuario_id']).order_by('id_evaluacion').last()
                request.session['id_evaluacion_activa'] = ultima.id_evaluacion if ultima else None
                
            return JsonResponse({'success': True})
        except Exception as e:
            return JsonResponse({'success': False, 'error': str(e)}, status=500)
            
    return JsonResponse({'success': False, 'error': 'Método no permitido'}, status=400)

def vista_dashboard(request):
    """
    Panel de Control Inicial de GUIOSS PRO-MAX.
    Mapea y calcula el progreso real del análisis FODA de manera idéntica a Resultados.
    Incluye el listado de auditorías históricas del usuario evaluador para el dropdown
    y determina la viabilidad en caliente al llegar al 100% de progreso.
    """
    if 'usuario_id' not in request.session:
        return redirect('vista_login')

    id_evaluacion = request.session.get('id_evaluacion_activa')
    if not id_evaluacion:
        ultima_eval = Evaluacion.objects.order_by('id_evaluacion').last()
        id_evaluacion = ultima_eval.id_evaluacion if ultima_eval else 1

    evaluacion_activa = Evaluacion.objects.filter(pk=id_evaluacion).select_related('id_proyecto', 'id_proyecto__id_empresa').first()

    # 1. Recuperar el historial completo de auditorías del usuario logueado para el selector del perfil
    mis_evaluaciones = Evaluacion.objects.filter(
        id_usuario_id=request.session['usuario_id']
    ).order_by('-id_evaluacion')

    # 2. Recuperar las calificaciones reales que ya existen en la base de datos
    respuestas_dict = {}
    try:
        for resp in MatrizRespuesta.objects.filter(id_evaluacion_id=id_evaluacion):
            respuestas_dict[resp.id_subfactor_id] = float(resp.valor_calificacion)
    except Exception as e:
        print("Error recuperando respuestas en dashboard:", e)

    # 3. Reconstruir exactamente el mismo catálogo consolidado (CSV + Sesión)
    consolidado_factores = {}
    estados_session = request.session.get('estados_factores', {})
    personalizados = request.session.get('catalogo_personalizado', {})

    ruta_factors_csv = os.path.join(settings.BASE_DIR, 'factors.csv')
    if os.path.exists(ruta_factors_csv):
        with open(ruta_factors_csv, mode='r', encoding='utf-8') as archivo:
            delimitador = '\t' if '\t' in archivo.read(2048) else ','
            archivo.seek(0)
            lector = csv.DictReader(archivo, delimiter=delimitador)
            for idx, fila in enumerate(lector, start=1):
                f_id = str(idx)
                if f_id in personalizados and personalizados[f_id].get('eliminado'):
                    continue
                if estados_session.get(f_id, "Activo") == "Inactivo":
                    continue

                if f_id in personalizados:
                    nombre_factor = personalizados[f_id]['nombre']
                    alcance = personalizados[f_id]['alcance']
                else:
                    nombre_factor = (fila.get('Factor') or '').strip()
                    alcance = (fila.get('Alcance') or ('Interno' if idx in [3, 4, 5, 6] else 'Externo')).strip()

                if nombre_factor:
                    consolidado_factores[nombre_factor.lower().strip()] = {
                        'nombre': nombre_factor,
                        'alcance': alcance,
                        'id_dimension': f_id,
                        'sumatoria_notas': 0.0,
                        'cantidad_subfactores': 0
                    }

    # Cargar factores nuevos de administración
    for f_id, f in personalizados.items():
        if f_id.startswith('new_') and not f.get('eliminado') and estados_session.get(f_id, "Activo") == "Activo":
            consolidado_factores[f['nombre'].lower().strip()] = {
                'nombre': f['nombre'],
                'alcance': f['alcance'],
                'id_dimension': f_id,
                'sumatoria_notas': 0.0,
                'cantidad_subfactores': 0
            }

    # 4. Mapear subfactores desde guiosad_data.csv para promediar notas reales
    ruta_subfactors_csv = os.path.join(settings.BASE_DIR, 'guiosad_data.csv')
    if os.path.exists(ruta_subfactors_csv):
        with open(ruta_subfactors_csv, mode='r', encoding='utf-8') as archivo:
            delimitador = '\t' if '\t' in archivo.read(2048) else ','
            archivo.seek(0)
            lector = csv.DictReader(archivo, delimiter=delimitador)
            for global_idx, fila in enumerate(lector, start=1):
                factor_map = (fila.get('Factor') or '').strip().lower()
                if factor_map in consolidado_factores and global_idx in respuestas_dict:
                    consolidado_factores[factor_map]['sumatoria_notas'] += respuestas_dict[global_idx]
                    consolidado_factores[factor_map]['cantidad_subfactores'] += 1

    # 5. Clasificar en cuadrantes FODA reales
    conteos = {'fortalezas': 0, 'oportunidades': 0, 'debilidades': 0, 'amenazas': 0}
    factores_evaluados_count = 0
    total_factores = len(consolidado_factores)

    for f in consolidado_factores.values():
        if f['cantidad_subfactores'] > 0:
            factores_evaluados_count += 1
            promedio = round(f['sumatoria_notas'] / f['cantidad_subfactores'], 1)
            
            if f['alcance'] in ['Interno', 'Ambos']:
                if promedio >= 3.0: conteos['fortalezas'] += 1
                else: conteos['debilidades'] += 1
            else:
                if promedio >= 3.0: conteos['oportunidades'] += 1
                else: conteos['amenazas'] += 1

    # Calcular variables relacionales de progreso
    factores_pendientes = total_factores - factores_evaluados_count
    progreso_porcentaje = int((factores_evaluados_count / total_factores) * 100) if total_factores > 0 else 0

    # 🌟 EVALUACIÓN DE RECOMENDACIÓN CIENTÍFICA EN CALIENTE
    resultado_texto = "PENDIENTE"
    color_score_bg = "bg-white text-amber-500 border-slate-200/60"
    
    if evaluacion_activa:
        if factores_pendientes == 0 and total_factores > 0:
            # Lógica científica de corte basada en criticidades del cuadrante
            if conteos['amenazas'] > 0 or conteos['debilidades'] > 5:
                resultado_texto = "NO VIABLE"
                color_score_bg = "bg-red-50 text-red-600 border-red-100"
                if evaluacion_activa.resultado_final != "No viable":
                    evaluacion_activa.resultado_final = "No viable"
                    evaluacion_activa.save()
            else:
                resultado_texto = "VIABLE"
                color_score_bg = "bg-emerald-50 text-emerald-600 border-emerald-100"
                if evaluacion_activa.resultado_final != "Viable":
                    evaluacion_activa.resultado_final = "Viable"
                    evaluacion_activa.save()
        else:
            resultado_texto = evaluacion_activa.resultado_final.upper() if evaluacion_activa.resultado_final else "PENDIENTE"
            if "VIABLE" in resultado_texto and "NO" not in resultado_texto:
                color_score_bg = "bg-emerald-50 text-emerald-600 border-emerald-100"
            elif "NO" in resultado_texto:
                color_score_bg = "bg-red-50 text-red-600 border-red-100"

    context = {
        'id_evaluacion': id_evaluacion,
        'evaluacion': evaluacion_activa,
        'conteos': conteos,
        'progreso_porcentaje': progreso_porcentaje,
        'total_factores': total_factores,
        'factores_evaluados_count': factores_evaluados_count,
        'factores_pendientes': factores_pendientes,
        'resultado_texto': resultado_texto,
        'color_score_bg': color_score_bg,
        'evaluaciones_usuario': mis_evaluaciones
    }
    return render(request, 'core/dashboard.html', context)

def vista_factores(request):
    """
    Paso 1: Mapea factores unificando el CSV con los creados dinámicamente en sesión.
    Abastece el listado histórico de auditorías del usuario evaluador para el dropdown del perfil.
    """
    if 'usuario_id' not in request.session:
        return redirect('vista_login')

    id_evaluacion = request.session.get('id_evaluacion_activa')
    if not id_evaluacion:
        ultima_eval = Evaluacion.objects.order_by('id_evaluacion').last()
        id_evaluacion = ultima_eval.id_evaluacion if ultima_eval else 1

    evaluacion_activa = Evaluacion.objects.filter(pk=id_evaluacion).select_related('id_proyecto', 'id_proyecto__id_empresa').first()

    # 🌟 EXTRACTO PARA DROPDOWN: Recuperamos las auditorías históricas de este usuario
    mis_evaluaciones = Evaluacion.objects.filter(
        id_usuario_id=request.session['usuario_id']
    ).order_by('-id_evaluacion')

    config_paso1 = request.session.get('config_factores', {})
    estados_session = request.session.get('estados_factores', {})
    personalizados = request.session.get('catalogo_personalizado', {})

    factores_procesados = []
    ruta_factors_csv = os.path.join(settings.BASE_DIR, 'factors.csv')

    # 1. Cargar catálogo base
    if os.path.exists(ruta_factors_csv):
        with open(ruta_factors_csv, mode='r', encoding='utf-8') as archivo:
            delimitador = '\t' if '\t' in archivo.read(2048) else ','
            archivo.seek(0)
            lector = csv.DictReader(archivo, delimiter=delimitador)
            for idx, fila in enumerate(lector, start=1):
                f_id = str(idx)
                if f_id in personalizados and personalizados[f_id].get('eliminado'):
                    continue
                if estados_session.get(f_id, "Activo") == "Inactivo":
                    continue

                if f_id in personalizados:
                    nombre_factor = personalizados[f_id]['nombre']
                    sugerida = personalizados[f_id]['sugerida']
                    alcance_base = personalizados[f_id]['alcance']
                    dimension = personalizados[f_id]['dimension']
                else:
                    nombre_factor = (fila.get('Factor') or '').strip()
                    sugerida = (fila.get('Sugerida') or 'Importante').strip()
                    alcance_base = (fila.get('Alcance') or ('Interno' if idx in [3, 4, 5, 6] else 'Externo')).strip()
                    dimension = 'Tecnológica' if idx in [1, 4, 5] else 'Organizacional' if idx in [2, 6] else 'Económica' if idx == 3 else 'Legal' if idx == 7 else 'Estratégica'

                if not nombre_factor:
                    continue

                cfg_guardada = config_paso1.get(f_id, {})
                factores_procesados.append({
                    'id_dimension': f_id,
                    'nombre': nombre_factor,
                    'dimension': dimension,
                    'sugerida': sugerida,
                    'decisor_inicial': cfg_guardada.get('decisor', sugerida),
                    'alcance': cfg_guardada.get('alcance', alcance_base)
                })

    # 2. Cargar factores totalmente nuevos
    for f_id, f in personalizados.items():
        if f_id.startswith('new_') and not f.get('eliminado') and estados_session.get(f_id, "Activo") == "Activo":
            cfg_guardada = config_paso1.get(f_id, {})
            factores_procesados.append({
                'id_dimension': f_id,
                'nombre': f['nombre'],
                'dimension': f['dimension'],
                'sugerida': f['sugerida'],
                'decisor_inicial': cfg_guardada.get('decisor', f['sugerida']),
                'alcance': cfg_guardada.get('alcance', f['alcance'])
            })

    context = {
        'id_evaluacion': id_evaluacion,
        'evaluacion': evaluacion_activa,
        'factores': factores_procesados,
        'evaluaciones_usuario': mis_evaluaciones  # 🌟 Agregado para renderizar el dropdown
    }
    return render(request, 'core/factores.html', context)

def vista_cuestionario(request):
    """
    Paso 2: Carga y renderiza el cuestionario cualitativo secuencial (Subfactores).
    Mapea el CSV e inyecta los subfactores dinámicos y personalizados persistidos en la sesión.
    """
    if 'usuario_id' not in request.session:
        return redirect('vista_login')

    id_evaluacion = request.session.get('id_evaluacion_activa')
    if not id_evaluacion:
        ultima_eval = Evaluacion.objects.order_by('id_evaluacion').last()
        id_evaluacion = ultima_eval.id_evaluacion if ultima_eval else 1

    print(f"\n=======================================================")
    print(f"🚀 SINCRONIZANDO SUBFACTORES PARA EVALUACIÓN #{id_evaluacion}")
    print(f"=======================================================")

    # 🌟 REQUERIDO PARA EL DROPDOWN: Traemos las auditorías reales del usuario logueado
    mis_evaluaciones = Evaluacion.objects.filter(
        id_usuario_id=request.session['usuario_id']
    ).select_related('id_proyecto', 'id_proyecto__id_empresa').order_by('-id_evaluacion')

    # 1. Recuperar respuestas previas de la base de datos (Postgres)
    respuestas_existentes = {}
    try:
        for r in MatrizRespuesta.objects.filter(id_evaluacion_id=id_evaluacion):
            respuestas_existentes[str(r.id_subfactor_id)] = {
                'valor_calificacion': r.valor_calificacion
            }
        print(f"✅ Postgres: Se mapearon {len(respuestas_existentes)} calificaciones activas.")
    except Exception as e:
        print(f"❌ Postgres ERROR: Fallo al leer respuestas guardadas: {e}")

    # 2. Mapear el catálogo unificado (CSV + Sesión de administración)
    consolidado_factores = {}
    personalizados = request.session.get('catalogo_personalizado', {})
    estados_session = request.session.get('estados_factores', {})

    ruta_factors_csv = os.path.join(settings.BASE_DIR, 'factors.csv')
    
    if os.path.exists(ruta_factors_csv):
        with open(ruta_factors_csv, mode='r', encoding='utf-8') as archivo:
            delimitador = '\t' if '\t' in archivo.read(2048) else ','
            archivo.seek(0)
            lector = csv.DictReader(archivo, delimiter=delimitador)
            for idx, fila in enumerate(lector, start=1):
                f_id = str(idx)
                if f_id in personalizados and personalizados[f_id].get('eliminado'):
                    continue
                if estados_session.get(f_id, "Activo") == "Inactivo":
                    continue

                if f_id in personalizados:
                    nombre_factor = personalizados[f_id]['nombre']
                    dim = personalizados[f_id]['dimension']
                else:
                    nombre_factor = (fila.get('Factor') or '').strip()
                    dim = 'Tecnológica' if idx in [1, 4, 5] else 'Organizacional' if idx in [2, 6] else 'Económica' if idx == 3 else 'Legal' if idx == 7 else 'Estratégica'

                if nombre_factor:
                    consolidado_factores[nombre_factor.lower().strip()] = {
                        'id_dimension': f_id,
                        'nombre': nombre_factor,
                        'dimension': dim,
                        'subfactores': []
                    }

    for f_id, f in personalizados.items():
        if f_id.startswith('new_') and not f.get('eliminado') and estados_session.get(f_id, "Activo") == "Activo":
            consolidado_factores[f['nombre'].lower().strip()] = {
                'id_dimension': f_id,
                'nombre': f['nombre'],
                'dimension': f['dimension'],
                'subfactores': []
            }

    # 3. Inyectar desde guiosad_data.csv
    ruta_subfactors_csv = os.path.join(settings.BASE_DIR, 'guiosad_data.csv')
    if os.path.exists(ruta_subfactors_csv):
        with open(ruta_subfactors_csv, mode='r', encoding='utf-8') as archivo:
            delimitador = '\t' if '\t' in archivo.read(2048) else ','
            archivo.seek(0)
            lector = csv.DictReader(archivo, delimiter=delimitador)
            for global_idx, fila in enumerate(lector, start=1):
                factor_asociado = (fila.get('Factor') or '').strip().lower()
                sub_nombre = (fila.get('Subfactor') or '').strip()
                
                if factor_asociado in consolidado_factores and sub_nombre:
                    g_id_str = str(global_idx)
                    valor_inicial = ""
                    if g_id_str in respuestas_existentes:
                        valor_inicial = f"{float(respuestas_existentes[g_id_str]['valor_calificacion']):.1f}"

                    consolidado_factores[factor_asociado]['subfactores'].append({
                        'id_subfactor': g_id_str,
                        'nombre': sub_nombre,
                        'importancia_sugerida': (fila.get('Importancia Sugerida') or 'Importante').strip(),
                        'decisor_imp': 'Importante',
                        'valor_inicial': valor_inicial
                    })

    # 3.5 Reconstruir los subfactores personalizados usando el diccionario de sesión
    subfactores_custom = request.session.get('subfactores_personalizados', {})
    for sub_id, sub_data in subfactores_custom.items():
        dim_id = sub_data.get('id_dimension')
        
        for f in consolidado_factores.values():
            if str(f['id_dimension']) == str(dim_id):
                valor_inicial = ""
                db_id = sub_id.replace('custom_', '')
                if db_id in respuestas_existentes:
                    valor_inicial = f"{float(respuestas_existentes[db_id]['valor_calificacion']):.1f}"
                    
                f['subfactores'].append({
                    'id_subfactor': sub_id,
                    'nombre': sub_data.get('nombre'),
                    'importancia_sugerida': sub_data.get('sugerida_imp', 'Importante'),
                    'decisor_imp': 'Importante',
                    'valor_inicial': valor_inicial
                })
                break

    factores_cuestionario = list(consolidado_factores.values())
    
    def obtener_clave_orden(x):
        try: return int(x['id_dimension'])
        except (ValueError, TypeError): return 999

    try: factores_cuestionario = sorted(factores_cuestionario, key=obtener_clave_orden)
    except Exception as e: print(f"⚠️ Ordenación: {e}")

    context = {
        'id_evaluacion': id_evaluacion,
        'factores_cuestionario': factores_cuestionario,
        'evaluaciones_usuario': mis_evaluaciones  # 🌟 ENVIADO FIRMEMENTE AL TEMPLATE
    }
    return render(request, 'core/evaluacion.html', context)

def vista_resultados(request):
    """
    Paso 3: Procesa el dictamen global consolidando los factores del CSV con los nuevos en sesión.
    Abastece el listado de auditorías reales del usuario logueado para el dropdown del perfil.
    """
    if 'usuario_id' not in request.session:
        return redirect('vista_login')

    id_evaluacion = request.session.get('id_evaluacion_activa')
    if not id_evaluacion:
        ultima_eval = Evaluacion.objects.order_by('id_evaluacion').last()
        id_evaluacion = ultima_eval.id_evaluacion if ultima_eval else 1

    evaluacion_activa = Evaluacion.objects.filter(pk=id_evaluacion).select_related('id_proyecto', 'id_proyecto__id_empresa').first()

    # REQUERIDO PARA EL DROPDOWN: Traemos las auditorías reales del usuario logueado
    mis_evaluaciones = Evaluacion.objects.filter(
        id_usuario_id=request.session['usuario_id']
    ).select_related('id_proyecto', 'id_proyecto__id_empresa').order_by('-id_evaluacion')

    respuestas_dict = {}
    try:
        for resp in MatrizRespuesta.objects.filter(id_evaluacion_id=id_evaluacion):
            respuestas_dict[resp.id_subfactor_id] = float(resp.valor_calificacion)
    except Exception as e:
        print("Error recuperando respuestas para resultados:", e)

    consolidado_factores = {}
    estados_session = request.session.get('estados_factores', {})
    personalizados = request.session.get('catalogo_personalizado', {})

    # 1. Leer factores base
    ruta_factors_csv = os.path.join(settings.BASE_DIR, 'factors.csv')
    if os.path.exists(ruta_factors_csv):
        with open(ruta_factors_csv, mode='r', encoding='utf-8') as archivo:
            delimitador = '\t' if '\t' in archivo.read(2048) else ','
            archivo.seek(0)
            lector = csv.DictReader(archivo, delimiter=delimitador)
            for idx, fila in enumerate(lector, start=1):
                f_id = str(idx)
                if f_id in personalizados and personalizados[f_id].get('eliminado'):
                    continue
                if estados_session.get(f_id, "Activo") == "Inactivo":
                    continue

                if f_id in personalizados:
                    nombre_factor = personalizados[f_id]['nombre']
                    dimension = personalizados[f_id]['dimension']
                    alcance = personalizados[f_id]['alcance']
                else:
                    nombre_factor = (fila.get('Factor') or '').strip()
                    dimension = 'Tecnológica' if idx in [1, 4, 5] else 'Organizacional' if idx in [2, 6] else 'Económica' if idx == 3 else 'Legal' if idx == 7 else 'Efinanciera'
                    alcance = (fila.get('Alcance') or ('Interno' if idx in [3, 4, 5, 6] else 'Externo')).strip()

                if nombre_factor:
                    consolidado_factores[nombre_factor.lower().strip()] = {
                        'nombre': nombre_factor,
                        'dimension': dimension,
                        'alcance': alcance,
                        'id_dimension': f_id,
                        'sumatoria_notas': 0.0,
                        'cantidad_subfactores': 0
                    }

    # 2. Cargar factores totalmente nuevos
    for f_id, f in personalizados.items():
        if f_id.startswith('new_') and not f.get('eliminado') and estados_session.get(f_id, "Activo") == "Activo":
            consolidado_factores[f['nombre'].lower().strip()] = {
                'nombre': f['nombre'],
                'dimension': f['dimension'],
                'alcance': f['alcance'],
                'id_dimension': f_id,
                'sumatoria_notas': 0.0,
                'cantidad_subfactores': 0
            }

    # 3. Recorrer guiosad_data.csv para inyectar promedios reales
    ruta_subfactors_csv = os.path.join(settings.BASE_DIR, 'guiosad_data.csv')
    if os.path.exists(ruta_subfactors_csv):
        with open(ruta_subfactors_csv, mode='r', encoding='utf-8') as archivo:
            delimitador = '\t' if '\t' in archivo.read(2048) else ','
            archivo.seek(0)
            lector = csv.DictReader(archivo, delimiter=delimitador)
            for global_idx, fila in enumerate(lector, start=1):
                factor_map = (fila.get('Factor') or '').strip().lower()
                if factor_map in consolidado_factores and global_idx in respuestas_dict:
                    consolidado_factores[factor_map]['sumatoria_notas'] += respuestas_dict[global_idx]
                    consolidado_factores[factor_map]['cantidad_subfactores'] += 1

    factores_procesados = []
    conteos = {'fortalezas': 0, 'oportunidades': 0, 'debilidades': 0, 'amenazas': 0}

    for k, f in consolidado_factores.items():
        promedio_redondeado = 0.0
        clasificacion = "Pendiente"
        
        if f['cantidad_subfactores'] > 0:
            promedio_redondeado = round(f['sumatoria_notas'] / f['cantidad_subfactores'], 1)
            if f['alcance'] in ['Interno', 'Ambos']:
                if promedio_redondeado >= 3.0:
                    clasificacion = "Fortaleza"
                    conteos['fortalezas'] += 1
                else:
                    clasificacion = "Debilidad"
                    conteos['debilidades'] += 1
            else:
                if promedio_redondeado >= 3.0:
                    clasificacion = "Oportunidad"
                    conteos['oportunidades'] += 1
                else:
                    clasificacion = "Amenaza"
                    conteos['amenazas'] += 1

        factores_procesados.append({
            'nombre': f['nombre'],
            'dimension': f['dimension'],
            'alcance': f['alcance'],
            'ponderacion': promedio_redondeado,
            'clasificacion': clasificacion,
            'id_dimension': f['id_dimension']
        })

    def obtener_clave_orden(x):
        try: return int(x['id_dimension'])
        except ValueError: return float('inf')

    factores_procesados = sorted(factores_procesados, key=obtener_clave_orden)

    letra = "B"
    dictamen_titulo = "Adopción Recomendada con Reservas"
    dictamen_desc = "Los factores positivos son favorables, pero existen algunas áreas que requieren atención."
    
    if evaluacion_activa:
        if evaluacion_activa.resultado_final == "Viable":
            letra = "A"
            dictamen_titulo = "Adopción Altamente Recomendada"
            dictamen_desc = "La solución cumple óptimamente con los requisitos institucionales."
        elif evaluacion_activa.resultado_final == "No viable":
            letra = "C"
            dictamen_titulo = "Adopción No Recomendada"
            dictamen_desc = "Se han detectado amenazas críticas o debilidades severas."

    context = {
        'id_evaluacion': id_evaluacion,
        'evaluacion': evaluacion_activa,
        'factores': factores_procesados,
        'conteos': conteos,
        'letra': letra,
        'dictamen_titulo': dictamen_titulo,
        'dictamen_desc': dictamen_desc,
        'evaluaciones_usuario': mis_evaluaciones
    }
    return render(request, 'core/resultados.html', context)

def vista_administracion(request):
    """
    Panel de Administración: Carga el catálogo consolidador unificado de factores.
    Abastece el listado histórico de auditorías del usuario evaluador para el dropdown del perfil.
    """
    if 'usuario_id' not in request.session:
        return redirect('vista_login')

    id_evaluacion = request.session.get('id_evaluacion_activa')
    if not id_evaluacion:
        ultima_eval = Evaluacion.objects.order_by('id_evaluacion').last()
        id_evaluacion = ultima_eval.id_evaluacion if ultima_eval else 1

    # 🌟 EXTRACTO PARA DROPDOWN: Recuperamos las auditorías históricas de este usuario
    mis_evaluaciones = Evaluacion.objects.filter(
        id_usuario_id=request.session['usuario_id']
    ).select_related('id_proyecto', 'id_proyecto__id_empresa').order_by('-id_evaluacion')

    estados_session = request.session.get('estados_factores', {})
    personalizados = request.session.get('catalogo_personalizado', {})

    # Mapeo inicial de subfactores por factor desde el CSV para contar totales
    conteos_subfactores = {}
    ruta_subfactors_csv = os.path.join(settings.BASE_DIR, 'guiosad_data.csv')
    if os.path.exists(ruta_subfactors_csv):
        with open(ruta_subfactors_csv, mode='r', encoding='utf-8') as archivo:
            delimitador = '\t' if '\t' in archivo.read(2048) else ','
            archivo.seek(0)
            lector = csv.DictReader(archivo, delimiter=delimitador)
            for fila in lector:
                f_nom = (fila.get('Factor') or '').strip().lower()
                if f_nom:
                    conteos_subfactores[f_nom] = conteos_subfactores.get(f_nom, 0) + 1

    factores_catalogo = []
    ruta_factors_csv = os.path.join(settings.BASE_DIR, 'factors.csv')

    # 1. Procesar catálogo base de factores
    if os.path.exists(ruta_factors_csv):
        with open(ruta_factors_csv, mode='r', encoding='utf-8') as archivo:
            delimitador = '\t' if '\t' in archivo.read(2048) else ','
            archivo.seek(0)
            lector = csv.DictReader(archivo, delimiter=delimitador)
            for idx, fila in enumerate(lector, start=1):
                f_id = str(idx)
                if f_id in personalizados and personalizados[f_id].get('eliminado'):
                    continue

                if f_id in personalizados:
                    nombre_factor = personalizados[f_id]['nombre']
                    sugerida = personalizados[f_id]['sugerida']
                    alcance = personalizados[f_id]['alcance']
                    dimension = personalizados[f_id]['dimension']
                else:
                    nombre_factor = (fila.get('Factor') or '').strip()
                    sugerida = (fila.get('Sugerida') or 'Importante').strip()
                    alcance = (fila.get('Alcance') or ('Interno' if idx in [3, 4, 5, 6] else 'Externo')).strip()
                    dimension = 'Tecnológica' if idx in [1, 4, 5] else 'Organizacional' if idx in [2, 6] else 'Económica' if idx == 3 else 'Legal' if idx == 7 else 'Estratégica'

                if nombre_factor:
                    factores_catalogo.append({
                        'id': f_id,
                        'nombre': nombre_factor,
                        'dimension': dimension,
                        'sugerida': sugerida,
                        'alcance': alcance,
                        'total_subfactores': conteos_subfactores.get(nombre_factor.lower(), 0),
                        'estado': estados_session.get(f_id, "Activo")
                    })

    # 2. Procesar factores nuevos agregados en sesión
    for f_id, f in personalizados.items():
        if f_id.startswith('new_') and not f.get('eliminado'):
            factores_catalogo.append({
                'id': f_id,
                'nombre': f['nombre'],
                'dimension': f['dimension'],
                'sugerida': f['sugerida'],
                'alcance': f['alcance'],
                'total_subfactores': 0,
                'estado': estados_session.get(f_id, "Activo")
            })

    def obtener_clave_orden(x):
        try: return int(x['id'])
        except (ValueError, TypeError): return 9999

    factores_catalogo = sorted(factores_catalogo, key=obtener_clave_orden)

    context = {
        'factores': factores_catalogo,
        'evaluaciones_usuario': mis_evaluaciones,  # 🌟 Suministrado al dropdown
        'id_evaluacion': id_evaluacion
    }
    return render(request, 'core/administracion.html', context)










