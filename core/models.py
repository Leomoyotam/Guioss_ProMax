from django.db import models

# =====================================================================
# 1. Tabla: usuario_evaluador
# =====================================================================
class UsuarioEvaluador(models.Model):
    id_usuario = models.AutoField(primary_key=True)
    nombre_completo = models.CharField(max_length=150)
    correo_institucional = models.EmailField(max_length=150, unique=True)
    contrasena_hash = models.CharField(max_length=255)
    rol_organizacional = models.CharField(max_length=100) # 👈 Asegúrate de que se llame igual que en views.py

    class Meta:
        db_table = 'usuario_evaluador'

# =====================================================================
# 2. Tabla: empresa
# =====================================================================
class Empresa(models.Model):
    id_empresa = models.AutoField(primary_key=True)
    nombre_empresa = models.CharField(max_length=150)
    sector = models.CharField(max_length=100)
    tamano_empresa = models.CharField(max_length=50) # Micro, Pequeña, Mediana, Grande
    pais = models.CharField(max_length=80)
    ciudad = models.CharField(max_length=80)

    class Meta:
        db_table = 'empresa'

    def __str__(self):
        return self.nombre_empresa

# =====================================================================
# 3. Tabla: proyecto_software
# =====================================================================
class ProyectoSoftware(models.Model):
    id_proyecto = models.AutoField(primary_key=True)
    nombre_sistema = models.CharField(max_length=150)
    version_software = models.CharField(max_length=50)
    proveedor = models.CharField(max_length=150)
    tipo_licencia = models.CharField(max_length=80)
    id_usuario = models.ForeignKey(UsuarioEvaluador, on_delete=models.RESTRICT, db_column='id_usuario')
    id_empresa = models.ForeignKey(Empresa, on_delete=models.RESTRICT, db_column='id_empresa')

    class Meta:
        db_table = 'proyecto_software'

    def __str__(self):
        return self.nombre_sistema

# =====================================================================
# 4. Tabla: dimension_evaluacion
# =====================================================================
class DimensionEvaluacion(models.Model):
    id_dimension = models.AutoField(primary_key=True)
    nombre_dimension = models.CharField(max_length=120, unique=True)
    descripcion = models.TextField()

    class Meta:
        db_table = 'dimension_evaluacion'

    def __str__(self):
        return self.nombre_dimension

# =====================================================================
# 5. Tabla: subfactor_adopcion
# =====================================================================
class SubfactorAdopcion(models.Model):
    id_subfactor = models.AutoField(primary_key=True)
    nombre_subfactor = models.CharField(max_length=150)
    peso_asignado = models.DecimalField(max_digits=5, decimal_places=2) # Entre 0 y 1
    id_dimension = models.ForeignKey(DimensionEvaluacion, on_delete=models.CASCADE, db_column='id_dimension')

    class Meta:
        db_table = 'subfactor_adopcion'

    def __str__(self):
        return self.nombre_subfactor

# =====================================================================
# 6. Tabla: evaluacion
# =====================================================================
class Evaluacion(models.Model):
    id_evaluacion = models.AutoField(primary_key=True)
    fecha_evaluacion = models.DateField(auto_now_add=True)
    indice_viabilidad = models.DecimalField(max_digits=5, decimal_places=2) # Entre 0 y 100
    resultado_final = models.CharField(max_length=100) # Viable, Viable con reservas, No viable
    id_proyecto = models.ForeignKey(ProyectoSoftware, on_delete=models.CASCADE, db_column='id_proyecto')
    id_usuario = models.ForeignKey(UsuarioEvaluador, on_delete=models.RESTRICT, db_column='id_usuario')

    class Meta:
        db_table = 'evaluacion'

# =====================================================================
# 7. Tabla: matriz_respuesta
# =====================================================================
class MatrizRespuesta(models.Model):
    id_respuesta = models.AutoField(primary_key=True)
    valor_calificacion = models.DecimalField(max_digits=5, decimal_places=2) # Entre 0 y 100
    id_evaluacion = models.ForeignKey(Evaluacion, on_delete=models.CASCADE, db_column='id_evaluacion')
    id_subfactor = models.ForeignKey(SubfactorAdopcion, on_delete=models.RESTRICT, db_column='id_subfactor')

    class Meta:
        db_table = 'matriz_respuesta'
        unique_together = (('id_evaluacion', 'id_subfactor'),)

# =====================================================================
# 8. Tabla: informe
# =====================================================================
class Informe(models.Model):
    id_informe = models.AutoField(primary_key=True)
    fecha_generacion = models.DateField(auto_now_add=True)
    recomendacion = models.TextField()
    id_evaluacion = models.ForeignKey(Evaluacion, on_delete=models.CASCADE, db_column='id_evaluacion')

    class Meta:
        db_table = 'informe'

from django.db import models

