# Arquitectura de Auto-P2

## 1. Interfaz de línea de comandos (CLI)

El módulo `cli.py` constituye el punto de entrada de la aplicación. Utiliza la biblioteca estándar `argparse` para procesar los argumentos y coordina las tareas de validación, construcción y gestión del escenario, delegando su implementación en los módulos correspondientes.

### 1.1. Descripción declarativa del escenario

La arquitectura distingue tres niveles:

- **Descripción declarativa:** fichero YAML que especifica la topología, los componentes del escenario y sus parámetros.
- **Representación en memoria:** objetos Python que modelan los componentes del escenario y sus relaciones.
- **Infraestructura desplegada:** recursos gestionados mediante libvirt y Open vSwitch, junto con los ficheros generados para las máquinas virtuales.

Cada ejecución del CLI lee y valida la descripción del escenario y construye una nueva instancia de `Scenario`. Esta construcción no crea recursos reales, sino que genera el modelo sobre el que se ejecutará la operación solicitada.

Los objetos Python son, por tanto, temporales, mientras que la infraestructura desplegada persiste entre ejecuciones. Esto permite ejecutar cada comando de forma independiente, sin mantener un proceso permanente ni serializar el estado del escenario.

> [!IMPORTANT] 
> la descripción del escenario y sus parámetros deben mantenerse inalterados durante todo su ciclo de vida, desde `define` hasta `undefine`. Esta restricción es un compromiso del diseño actual para evitar la generación de ficheros adicionales de persistencia del estado.

### 1.2. Flujo de ejecución

La función `main()` coordina las etapas comunes a todos los comandos operativos:

1. Procesamiento de argumentos e inicialización del logging.
2. Validación del directorio de trabajo, del fichero `auto-p2.json` y de las dependencias externas.
3. Lectura del escenario YAML, resolución de parámetros y validación estructural y semántica.
4. Construcción de la instancia de `Scenario`.
5. Ejecución del comando solicitado.

```mermaid
flowchart TD
    A["auto-p2 &lt;command&gt;"] --> B["cli.main()"]
    B --> C["Argumentos y logging"]
    C --> D["Validación del entorno y configuración"]
    D --> E["Resolución de parámetros y validación"]
    F["Descripción YAML"] --> E
    E --> G["Scenario(scenario_description)"]
    G --> H["args.handler(args, scenario)"]
    H --> I["commands/&lt;command&gt;.py"]
    I --> J["Operación sobre Scenario"]
```

Este flujo garantiza que todos los comandos operan sobre un modelo previamente validado. El CLI también centraliza el tratamiento de excepciones y los códigos de salida del programa.

### 1.3. Organización de los comandos

Cada comando se implementa en un módulo independiente dentro del paquete `commands`:

```text
commands/
├── __init__.py
├── define.py
├── start.py
├── stop.py
├── undefine.py
├── console.py
└── monitor.py
```

Todos los módulos siguen una interfaz común:

- `register()`: registra el comando en el parser, incluyendo sus argumentos, opciones y mensajes de ayuda.
- `execute()`: ejecuta la operación correspondiente utilizando los argumentos recibidos y la instancia de `Scenario`.

Durante el registro, la función `execute()` se asocia al atributo `handler` del parser correspondiente, permitiendo ejecutar cualquier comando mediante:

```python
return args.handler(args, scenario)
```

Esta organización evita estructuras condicionales para seleccionar la operación y establece una separación clara de responsabilidades:

| Componente | Responsabilidad |
| --- | --- |
| `cli.py` | Inicialización, validación y coordinación de la ejecución. |
| `commands/` | Interfaz y comportamiento específico de cada comando. |
| `Scenario` | Representación y gestión del escenario virtual. |

La lógica de virtualización queda desacoplada del CLI, permitiendo utilizar las clases directamente desde otros programas Python. Asimismo, añadir un nuevo comando únicamente requiere implementar su módulo y registrarlo en el parser, sin modificar el flujo general de ejecución.

## 2. Validación

El paquete `validation` se encarga de comprobar que el entorno de ejecución, la configuración y la descripción del escenario son válidos antes de construir su representación en memoria.

La validación es independiente de la lógica de virtualización: no crea ni modifica recursos del escenario.

```text
validation/
├── __init__.py
├── workspace.py
├── config.py
├── dependencies.py
├── scenario_schema.py
└── scenario_schema.json
```

El fichero `__init__.py` expone las cuatro funciones principales de validación, permitiendo al CLI utilizarlas sin conocer la organización interna del paquete.

### 2.1. Validación del entorno de trabajo (`workspace.py`)

Comprueba la existencia y el formato de los ficheros necesarios para ejecutar la herramienta.

| Función | Responsabilidad |
| --- | --- |
| `validate_workspace()` | Coordina la validación de los ficheros del directorio de trabajo. |
| `validate_file()` | Comprueba que un fichero existe y es un fichero regular. |
| `validate_base_image()` | Comprueba mediante `qemu-img info` que la imagen base tiene formato QCOW2. |
| `validate_vm_template()` | Comprueba que la plantilla XML está correctamente formada mediante `lxml`. |
| `validate_json()` | Comprueba que el fichero JSON es sintácticamente válido. |

La validación de la plantilla XML es únicamente sintáctica, por lo que se presupone que su estructura es compatible con la utilizada por la herramienta.

### 2.2. Validación de la configuración (`config.py`)

La función `validate_config()` lee el fichero `auto-p2.json`, comprueba sus parámetros y devuelve un diccionario con la configuración validada.

Actualmente se validan dos parámetros:

- `num_servers`: entero obligatorio comprendido entre 1 y 5.
- `debug`: booleano opcional cuyo valor por defecto es `False`.

Estos parámetros permiten personalizar el escenario y configurar el nivel de detalle del logging.

### 2.3. Validación de dependencias (`dependencies.py`)

Comprueba la disponibilidad de las herramientas externas necesarias para la virtualización y configuración de red.

| Función | Responsabilidad |
| --- | --- |
| `validate_dependencies()` | Recorre la colección de ejecutables requeridos. |
| `validate_dependency()` | Comprueba mediante `shutil.which()` que un ejecutable está disponible en el `PATH`. |

Esta comprobación verifica la disponibilidad de los ejecutables, pero no el estado de los servicios ni los permisos del usuario.

### 2.4. Validación del escenario (`scenario_schema.py`)

La validación del escenario se divide en tres etapas: resolución de parámetros, validación estructural y validación semántica.

```mermaid
flowchart TD
    A["Descripción YAML"] --> C["resolve_parameters()"]
    B["Configuración JSON"] --> C
    C --> D["validate_yaml_structure()"]
    E["scenario_schema.json"] --> D
    D --> F["validate_topology()"]
    F --> G["Diccionario del escenario validado"]
```

La función `validate_scenario()` coordina estas etapas y devuelve la descripción validada, que posteriormente utilizará el constructor de `Scenario`.

#### Resolución de parámetros

La función `resolve_parameters()` sustituye las expresiones `${parameter}` presentes en el YAML por los valores proporcionados en la configuración y convierte el resultado en un diccionario Python mediante `PyYAML`.

La sustitución se realiza en memoria, sin modificar el fichero YAML original.

#### Validación estructural

La función `validate_yaml_structure()` utiliza la biblioteca `jsonschema` para comprobar que la descripción cumple el esquema definido en `scenario_schema.json`.

Este esquema establece los campos obligatorios y opcionales, los tipos de datos, los valores permitidos y la estructura de los diferentes componentes del escenario.

Se incorporan además dos validadores de formato personalizados mediante la biblioteca estándar `ipaddress`:

| Función | Responsabilidad |
| --- | --- |
| `check_ipv4_network()` | Valida subredes IPv4 expresadas en notación CIDR. |
| `check_ipv4_interface()` | Valida direcciones IPv4 acompañadas de su prefijo de red. |

#### Validación semántica

JSON Schema permite validar la estructura de la descripción, pero no todas las relaciones entre sus componentes. Por ello, `validate_topology()` coordina una serie de comprobaciones adicionales:

| Función | Responsabilidad |
| --- | --- |
| `validate_networks()` | Comprueba los identificadores, las subredes y la ausencia de solapamientos. |
| `validate_routers()` | Valida las interfaces y las referencias a redes de las máquinas con capacidad de encaminamiento. |
| `validate_network_attachments()` | Comprueba las conexiones de las redes y sus puertas de enlace. |
| `validate_connectivity()` | Comprueba que todas las redes forman parte de una única topología conectada. |
| `validate_hosts()` | Valida las conexiones del equipo anfitrión al escenario. |
| `validate_explicit_addresses()` | Comprueba las direcciones IP especificadas explícitamente. |
| `reserve_address()` | Registra las direcciones explícitas durante la validación, comprobando su pertenencia a la subred y evitando duplicidades. |
| `validate_network_capacity()` | Comprueba que cada subred dispone de suficientes direcciones IP para sus dispositivos. |
| `validate_machine_ids()` | Comprueba la validez y unicidad de los identificadores de las máquinas, incluidos los generados automáticamente. |

La validación semántica garantiza la coherencia del modelo según

## 3. Virtualización

El paquete `virtualization` contiene las clases y funciones responsables de representar, construir, configurar y gestionar los componentes del escenario virtual.

```text
virtualization/
├── __init__.py
├── scenario.py
├── vm.py
├── network.py
└── images.py
```

### 3.1. Modelo de clases

El modelo utiliza programación orientada a objetos y la biblioteca estándar `dataclasses` para representar los componentes del escenario.

```mermaid
classDiagram
    Scenario "1" *-- "0..*" VM : machines
    Scenario "1" *-- "1..*" NET : networks
    Scenario "1" *-- "0..*" Interface : host_interfaces

    VM "1" *-- "1..*" Interface
    Interface "1" *-- "0..*" Route
    Interface --> NET : network

    VM <|-- Client
    VM <|-- Server
    VM <|-- Router
    Router <|-- Firewall
    Router <|-- LoadBalancer

    Firewall "1" *-- "0..*" FirewallRule
    LoadBalancer --> Server : backend_servers
```

La arquitectura se basa en tres mecanismos:

- **Herencia:** las máquinas especializadas reutilizan las operaciones comunes de `VM`. A su vez, `Firewall` y `LoadBalancer` heredan de `Router`, ya que también realizan funciones de encaminamiento.
- **Polimorfismo:** las máquinas se gestionan mediante una colección común de objetos `VM`, independientemente de su rol. Cada subclase especializa su configuración sobrescribiendo `generate_user_data()`.
- **Composición:** el escenario contiene máquinas, redes e interfaces del host. Cada máquina contiene interfaces y cada interfaz contiene sus correspondientes rutas.

### 3.2. Representación y gestión del escenario (`scenario.py`)

La clase `Scenario` representa la topología completa y coordina las operaciones sobre sus componentes.

Sus principales atributos son:

| Atributo | Tipo | Descripción |
| --- | --- | --- |
| `name` | `str` | Nombre del escenario. |
| `machines` | `dict[str, VM]` | Máquinas virtuales indexadas por identificador. |
| `networks` | `dict[str, NET]` | Redes virtuales indexadas por identificador. |
| `host_interfaces` | `dict[str, Interface]` | Conexiones del equipo anfitrión al escenario. |

El uso de diccionarios permite acceder directamente a los componentes mediante sus identificadores, sin necesidad de mantener colecciones independientes para cada tipo de máquina o red.

#### Construcción del escenario

El constructor recibe la descripción previamente validada y genera su representación en memoria mediante las siguientes funciones:

| Función | Responsabilidad |
| --- | --- |
| `_build_networks()` | Instancia las redes virtuales. |
| `_reserve_explicit_addresses()` | Reserva las direcciones IP especificadas en la descripción para evitar asignaciones duplicadas. |
| `_build_host_interfaces()` | Construye las interfaces del equipo anfitrión. |
| `_build_routers()` | Instancia routers, cortafuegos y balanceadores, configurando sus interfaces y registrando las puertas de enlace. |
| `_build_endpoints()` | Genera las máquinas cliente y servidor, sus interfaces y rutas por defecto. |
| `_allocate_address()` | Asigna la primera dirección IP disponible de una subred. |
| `_assign_backend_servers()` | Asocia los servidores a sus correspondientes balanceadores de carga. |
| `_build_routes()` | Genera las rutas necesarias para interconectar las redes. |

Las direcciones IP explícitas se reservan antes de realizar cualquier asignación automática. Las interfaces de los routers se construyen antes que las de los clientes y servidores para que estos últimos puedan conocer la dirección de su puerta de enlace.

#### Encaminamiento automático

El cálculo de rutas se realiza mediante un algoritmo de búsqueda en anchura (BFS), considerando las redes como nodos y las máquinas con capacidad de encaminamiento como elementos de interconexión.

| Función | Responsabilidad |
| --- | --- |
| `_build_routes()` | Inicia el cálculo de rutas para los routers y el equipo anfitrión. |
| `_get_connected_routers()` | Obtiene los routers conectados a una determinada red y sus interfaces correspondientes. |
| `_calculate_routes()` | Recorre la topología mediante BFS, determinando la interfaz de salida y el siguiente salto para alcanzar cada red remota. |

El algoritmo parte de las redes directamente conectadas, explora las redes alcanzables a través de los routers vecinos y conserva el primer salto de cada camino descubierto.

Esto permite generar rutas estáticas sin depender de una topología concreta ni de direcciones IP codificadas en el programa. En caso de existir varios caminos de igual longitud, se selecciona el primero descubierto.

#### Gestión del escenario

| Método | Responsabilidad |
| --- | --- |
| `define()` | Crea las redes, configura las interfaces del host y define las máquinas virtuales. |
| `start()` | Arranca el escenario completo o una máquina concreta. |
| `stop()` | Solicita el apagado del escenario completo o de una máquina concreta. |
| `undefine()` | Elimina las máquinas, sus ficheros asociados y las redes virtuales, previa comprobación de que las máquinas están apagadas. |
| `console()` | Abre las consolas de las máquinas virtuales. |
| `monitor()` | Muestra periódicamente el estado y las métricas de los recursos desplegados. |
| `get_machine()` | Recupera una máquina mediante su identificador. |
| `get_defined_machines()` | Obtiene los identificadores de las máquinas definidas en libvirt. |
| `_configure_host_interfaces()` | Configura las direcciones IP y las rutas del equipo anfitrión. |

La clase `Scenario` coordina estas operaciones, delegando la gestión individual de los recursos en las clases `VM` y `NET`.

### 3.3. Máquinas virtuales (`vm.py`)

Este módulo define la clase base `VM`, sus especializaciones y las estructuras auxiliares necesarias para representar su configuración.

| Clase | Responsabilidad |
| --- | --- |
| `MachineRole` | Enumeración de los roles disponibles. |
| `Route` | Representa una ruta mediante su subred de destino y siguiente salto. |
| `Interface` | Representa una interfaz, su red, dirección IPv4 y rutas asociadas. |
| `FirewallRule` | Representa una regla de filtrado mediante su acción, protocolo, origen, destino y puerto. |
| `VM` | Implementa las operaciones comunes de todas las máquinas virtuales. |

#### Clase base `VM`

La clase `VM` almacena el identificador, rol, interfaces, configuración de IP forwarding y rutas a los ficheros asociados a la máquina.

Sus métodos se agrupan según su responsabilidad:

**Gestión del ciclo de vida**

| Método | Responsabilidad |
| --- | --- |
| `define_vm()` | Genera los recursos necesarios y registra la máquina mediante `virsh define`. |
| `start_vm()` | Arranca la máquina mediante `virsh start`. |
| `stop_vm()` | Solicita su apagado mediante `virsh shutdown`. |
| `undefine_vm()` | Elimina su definición en libvirt y los ficheros generados. |
| `show_console_vm()` | Abre la consola de la máquina mediante `xterm` y `virsh console`. |
| `is_active()` | Comprueba si la máquina está activa. |
| `get_info()` | Obtiene información y estadísticas de la máquina mediante `virsh`. |

**Generación de recursos y configuración**

| Método | Responsabilidad |
| --- | --- |
| `create_disk_image()` | Crea una imagen QCOW2 diferencial a partir de la imagen base. |
| `generate_xml()` | Genera la definición XML de la máquina a partir de la plantilla proporcionada. |
| `generate_meta_data()` | Genera los metadatos de cloud-init, incluyendo el identificador de instancia y el hostname. |
| `generate_network_config()` | Genera la configuración de interfaces, direcciones IP y rutas. |
| `generate_user_data()` | Genera la configuración común del sistema invitado. |
| `create_cloud_init_iso()` | Genera una imagen ISO con los tres ficheros de configuración de cloud-init. |

El proceso de definición de una máquina es común a todos los roles:

```mermaid
flowchart TD
    A["define_vm()"] --> B["create_disk_image()"]
    B --> C["create_cloud_init_iso()"]
    C --> D["generate_xml()"]
    D --> E["virsh define"]

    F["generate_meta_data()"] --> C
    G["generate_network_config()"] --> C
    H["generate_user_data()"] --> C
```

#### Especialización de las máquinas

Las subclases sobrescriben `generate_user_data()` para ampliar la configuración heredada mediante `super()`.

| Clase | Configuración específica |
| --- | --- |
| `Client` | Desactiva los servicios Apache y HAProxy. |
| `Server` | Activa Apache, personaliza la página web con su identificador y desactiva HAProxy. |
| `Router` | Habilita IP forwarding y desactiva Apache y HAProxy. |
| `Firewall` | Amplía la configuración de `Router` incorporando reglas de filtrado mediante nftables. |
| `LoadBalancer` | Amplía la configuración de `Router` activando HAProxy y configurando sus servidores backend. |

Además, las dos últimas clases incorporan métodos específicos:

- `generate_nftables_config()`: genera la configuración del cortafuegos a partir de las reglas declaradas en el escenario.
- `generate_haproxy_config()`: genera la configuración del balanceador, sus servidores backend y la interfaz web de estadísticas.

Esta especialización permite utilizar una única imagen base para todas las máquinas, independientemente de su función. La configuración específica se aplica mediante cloud-init durante el arranque.

### 3.4. Redes virtuales (`network.py`)

Este módulo representa las redes virtuales implementadas mediante bridges de Open vSwitch.

La enumeración `NetworkRole` distingue entre redes de clientes (`CLIENT`), servidores (`SERVER`) y tránsito (`TRANSIT`).

La clase `NET` almacena el identificador de la red, su rol, subred y, cuando corresponda, el identificador y dirección IP de su puerta de enlace.

| Método | Responsabilidad |
| --- | --- |
| `create_net()` | Crea un bridge mediante `ovs-vsctl add-br`. |
| `destroy_net()` | Elimina el bridge mediante `ovs-vsctl del-br`. |
| `check_net()` | Comprueba la existencia del bridge mediante `ovs-vsctl br-exists`. |
| `get_ports()` | Obtiene los puertos conectados al bridge mediante `ovs-vsctl list-ports`. |

Las redes no requieren operaciones de arranque o apagado independientes. Su creación y eliminación se corresponden con las operaciones `define` y `undefine` del escenario.

### 3.5. Imágenes de disco (`images.py`)

Este módulo contiene la función auxiliar `create_overlay()`, responsable de generar imágenes de disco diferenciales QCOW2 mediante `qemu-img`.

Cada máquina virtual dispone de su propia imagen diferencial, que referencia la imagen base común mediante un *backing file*.


```mermaid
flowchart TD
    A["Imagen base QCOW2"]
    B["C1.qcow2"] --> A
    C["FW.qcow2"] --> A
    D["LB.qcow2"] --> A
    E["S1.qcow2"] --> A
    F["S2.qcow2"] --> A
```

Las modificaciones realizadas por cada máquina se almacenan exclusivamente en su imagen diferencial, preservando la imagen base y reduciendo el espacio de almacenamiento necesario.

### 3.6. Monitorización

La monitorización se implementa en `Scenario.monitor()`, delegando la obtención de información individual en `VM.get_info()` y `NET.get_ports()`.

Se utilizan los comandos `virsh dominfo`, `virsh cpu-stats` y `virsh domstats` para obtener información sobre las máquinas virtuales, y `ovs-vsctl` para consultar las redes.

Las tasas de utilización de CPU, tráfico de red y actividad de disco se calculan a partir de la diferencia entre muestras consecutivas de los contadores acumulados y el tiempo transcurrido entre ellas.

La monitorización consulta el estado real de la infraestructura sin modificarla. Los datos se actualizan periódicamente hasta que el usuario interrumpe el comando.

### 3.7. Extensibilidad

La separación entre la descripción declarativa, la validación y las clases de virtualización permite incorporar nuevas topologías sin modificar las operaciones de gestión existentes, siempre que respeten el modelo y las restricciones definidos.

La incorporación de un nuevo tipo de máquina requiere ampliar el esquema de validación, implementar su correspondiente subclase y registrar su construcción en `Scenario`. Las operaciones comunes de definición, arranque, apagado y eliminación se reutilizan mediante herencia.