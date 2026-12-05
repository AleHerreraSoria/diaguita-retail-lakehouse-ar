# Imagen oficial de Microsoft con dependencias de navegadores preinstaladas
FROM mcr.microsoft.com/playwright/python:v1.43.0-jammy

# Establecer directorio de trabajo
WORKDIR /app

# Copiar e instalar dependencias de Python
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copiar el código fuente (aunque lo sobreescribiremos con un volumen para desarrollo)
COPY . .

# Comando por defecto (lo dejaremos en espera para ejecutar el script manualmente al principio)
CMD ["tail", "-f", "/dev/null"]