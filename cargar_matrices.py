import os
import django
import csv

# 1. Configurar el entorno de Django apuntando a tu proyecto GUIOSS_PROMAX
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'GUIOSS_PROMAX.settings')
django.setup()

from core.models import DimensionEvaluacion, SubfactorAdopcion

def importar_todo():
    print("🔄 Iniciando la lectura de tus CSV para guardarlos en PostgreSQL...")
    
    # Asegurar que existan las dimensiones básicas en la base de datos
    DimensionEvaluacion.objects.get_or_create(nombre_dimension='Tecnológica')
    DimensionEvaluacion.objects.get_or_create(nombre_dimension='Organizacional')
    DimensionEvaluacion.objects.get_or_create(nombre_dimension='Económica')

    # 2. Leer guiosad_data.csv y estructurar las relaciones
    try:
        with open('guiosad_data.csv', mode='r', encoding='utf-8') as f:
            reader = csv.reader(f, delimiter='\t')
            next(reader)  # Saltar cabecera (Dimensión, Factor, Subfactor)
            
            contador = 0
            for row in reader:
                if len(row) < 3:
                    continue
                
                nom_dimension = row[0].strip()
                nom_factor = row[1].strip()
                nom_subfactor = row[2].strip()
                
                # Buscar la dimensión correspondiente
                dim_obj = DimensionEvaluacion.objects.filter(nombre_dimension=nom_dimension).first()
                if not dim_obj:
                    continue
                
                # Combinamos el Factor y el Subfactor para guardarlo en la columna 'nombre_subfactor'
                # Ej: "Compatibilidad - El software utiliza formatos estándar"
                texto_completo_subfactor = f"{nom_factor} - {nom_subfactor}"
                
                # Insertar el Subfactor asociado a la dimensión con un peso por defecto de 1.00
                SubfactorAdopcion.objects.get_or_create(
                    nombre_subfactor=texto_completo_subfactor,
                    id_dimension=dim_obj,
                    defaults={'peso_asignado': 1.00}
                )
                contador += 1
                
        print(f"🚀 ¡Perfecto! Se han cargado {contador} subfactores con éxito en PostgreSQL.")
    except FileNotFoundError:
        print("❌ Error: No se encontró 'guiosad_data.csv' en la raíz.")

if __name__ == '__main__':
    importar_todo()