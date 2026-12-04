[Repositorio de Github](https://github.com/Ines023/CDPS_UPM_PracticaCreativa1)

# CLI tool para automatizar el escenario de simulación de la práctica 2.2

*Como los comandos que se especifican en el enunciado de la práctica están en inglés (`start`, `stop`, etc.), he decidido mantener este idioma en toda la implementación, incluyendo el código fuente, los mensajes de ayuda y los logs.*

Esta herramienta es flexible y permite desplegar diferentes escenarios de redes virtuales mediante la combinación de los siguientes componentes, siempre que se respeten las restricciones de topología establecidas.

(He sido muy ambiciosa, requiere hacer tests unitarios, una revisión de los logs/lo que se dirige a stdout y mayor validación respecto a parte del input de usuario.)

## Componentes del escenario

### Máquinas virtuales

- **Client:** máquina cliente desde la que se pueden realizar peticiones a los servidores.
- **Server:** servidor web Apache cuyo contenido por ahora solo es el nombre de la máquina que lo sirve.
- **Router:** máquina encargada del encaminamiento de paquetes entre diferentes redes.
- **Firewall:** router que incorpora reglas de filtrado de tráfico configurables mediante `nftables`.
- **LoadBalancer:** router que incorpora un balanceador de carga HAProxy, configurado automáticamente con los servidores correspondientes y una interfaz web de monitorización. (Podría permitirse configurarlo en el YAML con otras formas de distribuir la carga.)

### Redes virtuales

Se distinguen tres tipos de redes, implementadas mediante bridges de Open vSwitch:

- **Client:** red destinada a alojar máquinas cliente. Esta solo puede tener un GW.
- **Server:** red destinada a alojar servidores. Esta solo puede tener un GW.
- **Transit:** red de interconexión entre routers, cortafuegos y balanceadores de carga.

También se permite conectar el equipo anfitrión (*host*) a una o varias redes virtuales del escenario.

## Restricciones del escenario

Para garantizar la coherencia de la topología, se establecen las siguientes restricciones:

- El escenario debe contener al menos una red.
- Todas las redes deben formar parte de una única topología conectada.
- Los identificadores de las redes y de las máquinas virtuales deben ser únicos dentro de sus respectivas categorías.
- Las subredes IPv4 no pueden solaparse.
- Cada red de clientes o servidores debe disponer de una única máquina que actúe como puerta de enlace.
- Cada red de tránsito debe interconectar al menos dos máquinas con capacidad de encaminamiento.
- Los routers, cortafuegos y balanceadores de carga deben estar conectados a un mínimo de dos redes diferentes.
- Las direcciones IP deben pertenecer a la subred correspondiente y no pueden estar duplicadas.
- Cada subred debe disponer de suficientes direcciones IP para alojar todos sus dispositivos.
- Las interfaces conectadas a redes de tránsito deben tener una dirección IP especificada explícitamente.
- Las interfaces de los GW tomarán la primera dirección IP disponible de la red.

## Características de la herramienta

- Definición declarativa de escenarios mediante ficheros YAML. (Se proporcionan la práctica 2.2 y la creativa como ejemplo).
- Parametrización de los escenarios mediante variables a inlcuir en auto-p2.json .
- Validación estructural mediante JSON Schema y validación semántica de la topología.
- Asignación automática de direcciones IPv4.
- Cálculo automático de rutas mediante un algoritmo BFS.
- Creación de imágenes de disco diferenciales QCOW2 a partir de una imagen base común.
- Generación automática de los ficheros XML de definición de las máquinas virtuales.
- Configuración automática y persistente de las máquinas mediante cloud-init.
- Configuración automática de servidores Apache y balanceadores HAProxy.
- Definición de reglas de filtrado de tráfico mediante el fichero YAML del escenario.
- Gestión del ciclo de vida del escenario completo.
- Arranque, apagado y acceso a las consolas de máquinas virtuales individuales.
- Monitorización en tiempo real del estado de las máquinas, uso de CPU, memoria asignada, tráfico de red, actividad de disco y estado de las redes virtuales.
- Sistema de logging con distintos niveles de detalle.
- Ejecución directa desde el código fuente o instalación como paquete de Python.

La arquitectura del proyecto separa la definición, validación, construcción y despliegue de los escenarios, evitando que la lógica de virtualización dependa de una topología concreta.


## Instalación

### Requisitos previos

Para ejecutar Auto-P2 es necesario disponer de un sistema Linux con Python 3.10 o superior y un entorno de virtualización QEMU/KVM operativo.

Las siguientes herramientas deben estar instaladas y disponibles en el `PATH` del sistema:

| Dependencia | Descripción |
| --- | --- |
| `qemu-img` | Creación de imágenes de disco diferenciales en formato QCOW2. |
| `virsh` | Gestión del ciclo de vida de las máquinas virtuales mediante libvirt. |
| `ovs-vsctl` | Creación y gestión de bridges de Open vSwitch. |
| `genisoimage` | Generación de imágenes ISO de configuración de cloud-init. |
| `xterm` | Acceso a las consolas de las máquinas virtuales. |
| `ifconfig` | Configuración de las interfaces de red del equipo anfitrión. |
| `ip` | Configuración de las tablas de encaminamiento del equipo anfitrión. |

Los servicios de libvirt y Open vSwitch deben estar operativos. Asimismo, el usuario debe disponer de los permisos necesarios para realizar operaciones de virtualización y configuración de red mediante `sudo`.

Las dependencias de Python son:

- `lxml`: procesamiento y generación de ficheros XML.
- `PyYAML`: lectura y generación de ficheros YAML.
- `jsonschema`: validación de la estructura de los escenarios.

### Opción 1: Ejecución directa

Auto-P2 puede ejecutarse directamente desde el código fuente, sin necesidad de instalarlo como paquete de Python.

Desde el directorio raíz del proyecto, se recomienda crear y activar un entorno virtual:

```bash
python3 -m venv .venv
source .venv/bin/activate
```

Instalar las dependencias de Python:

```bash
python -m pip install lxml PyYAML jsonschema
```

Comprobar el funcionamiento del script:

```bash
python3 auto-p2.py --help
```

Alternativamente, se pueden conceder permisos de ejecución al script:

```bash
chmod +x auto-p2.py
./auto-p2.py --help
```

### Opción 2: Instalación como paquete

Auto-P2 también puede instalarse como paquete de Python, permitiendo ejecutar sus comandos desde cualquier directorio.

Desde el directorio raíz del proyecto:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install .
```

Las dependencias de Python se instalarán automáticamente.

Para comprobar que la instalación se ha realizado correctamente:

```bash
auto-p2 --help
```

El paquete proporciona dos comandos equivalentes:

```bash
auto-p2 --help
auto-p2.py --help
```

### Instalación en modo desarrollo

Durante el desarrollo del proyecto, se recomienda realizar una instalación en modo editable:

```bash
python -m pip install -e .
```

De esta forma, las modificaciones realizadas en el código fuente se aplicarán directamente, sin necesidad de reinstalar el paquete.

### Generación del paquete de distribución

El proyecto utiliza Hatchling como sistema de construcción del paquete.

Para generar los paquetes de distribución:

```bash
python -m pip install build
python -m build
```

Los ficheros generados se almacenarán en el directorio `dist/`, tanto en formato Wheel (`.whl`) como en formato de distribución de código fuente (`.tar.gz`).

El paquete Wheel puede instalarse de forma independiente al código fuente:

```bash
python -m pip install dist/*.whl
```

#### Alguna de la documentación utilizada para desarrollar la práctica

- [Subcomandos](https://docs.python.org/3.10/library/argparse.html#sub-commands)
- [Parser padre para atributos comunes](https://docs.python.org/3.10/library/argparse.html#parents)
- [Empaquetar la herramienta](https://packaging.python.org/en/latest/guides/creating-command-line-tools/): Junto al resto de la web de documentación.
- [Incluir plantillas yaml/json](https://setuptools.pypa.io/en/latest/userguide/datafiles.html)
- [Configuración del logger y diseño jerárquico](https://docs.python.org/3/library/logging.html)
- [Dataclasses para autogeneración de __init__](https://docs.python.org/es/3.9/library/dataclasses.html)
- [Uso de subprocess.run en vez de .call por recomendación de la documentación](https://docs.python.org/3/library/subprocess.html)
- [JSON Schemas](https://json-schema.org/understanding-json-schema/reference/type)
- [Schema validation in python](https://python-jsonschema.readthedocs.io/en/stable/validate/#the-basics)

(Por tiempo no he apuntado toda.)