import streamlit as st
from streamlit_image_annotation import pointdet
import io
import csv
from PIL import Image, ImageDraw
import pandas as pd
import os
from pathlib import Path
import glob
import json

# Folders
MODULE_DIR = Path(__file__).parent.absolute()
DATA_DIR = MODULE_DIR / "data"
IMAGE_DIR = DATA_DIR / "images"
ANN_DIR = DATA_DIR / "annotations"
REPORT_DIR = DATA_DIR / "reports"
LOG_FILE = DATA_DIR / "latest_session.log"

# Create all directories
DATA_DIR.mkdir(parents=True, exist_ok=True)
IMAGE_DIR.mkdir(parents=True, exist_ok=True)
ANN_DIR.mkdir(parents=True, exist_ok=True)
REPORT_DIR.mkdir(parents=True, exist_ok=True)

# Reemplazar la lista anterior por la del JSON
label_list = ['No_tincion', 'Baja_incompleta', 'Moderada_completa', 'Alta_completa']

# Ajustar colores (ejemplo sugerido, podés cambiarlos)
label_colors = {
    0: (128, 128, 128),  # Gris
    1: (0, 0, 255),      # Azul
    2: (255, 165, 0),    # Naranja
    3: (255, 0, 0)       # Rojo
}
actions = ['Agregar', 'Borrar', 'Borrar por Área', 'Reclasificar por Área']

# Mapeo de cada acción de la UI al "mode" que entiende el componente de React
ACTION_MODES = {
    'Agregar': 'Transform',
    'Borrar': 'Del',
    'Borrar por Área': 'AreaDel',
    'Reclasificar por Área': 'AreaLabel',
}

def init_session(session_state):
    session_state.update({
        'all_points': set(),
        'all_labels': {},
        'points': [],
        'labels': [],
        'csv_data': b"",  # Inicializar como bytes vacíos
        'report_data': b"",
        'ann_image': b"",
        'json_loaded': False
    })


def load_annotations_from_json(json_file):
    data = json.load(json_file)
    coords = data.get("result", {}).get("resultado", {}).get("coordinates", [])
    
    all_points = set()
    all_labels = {}
    
    for item in coords:
        x, y = int(item["x"]), int(item["y"])
        label_str = item.get("label", "")
        
        # Mapear el string del JSON al ID de tu label_list
        if label_str in label_list:
            label_id = label_list.index(label_str)
        else:
            label_id = 0 # Valor por defecto si hay una clase no reconocida
            
        point_tuple = (x, y)
        all_points.add(point_tuple)
        all_labels[point_tuple] = label_id
        
    return all_points, all_labels

def get_image():
    image = None     
    image_file_name = None
    img_path = None
    uploaded_json = None # <- Retorno seguro

    col1, col2 = st.columns(2)
    with col1:
        uploaded_img = st.file_uploader("Subir imagen WSI/Parche", type=["jpg", "jpeg", "png"])
    with col2:
        uploaded_json = st.file_uploader("Subir Coordenadas (JSON)", type=["json"])

    if uploaded_img is not None:
        image_file_name = uploaded_img.name
        image = Image.open(uploaded_img)
        img_path = f"{IMAGE_DIR}/{image_file_name}"
    else: 
        latest_image = check_latest_session_log()
        result = check_files(latest_image, IMAGE_DIR)

        if result:
            image_file_name = latest_image
            image_path = f"{IMAGE_DIR}/{latest_image}"
            if os.path.exists(image_path):
                image = Image.open(image_path)
                img_path = image_path
            else:
                st.error(f"Error: File '{image_path}' not found.")
        else:
            st.error("No image found in the latest session log.")

    return image, image_file_name, img_path, uploaded_json

def update_patch_data(session_state, all_points, all_labels):

    points = list(all_points)
    labels = [all_labels[point] for point in all_points]

    session_state['points'] = points
    session_state['labels'] = labels


def update_results(session_state, all_points, all_labels, file_name):

    points = list(all_points)
    labels = [all_labels[point] for point in all_points]

    # Create CSV content
    csv_buffer = io.StringIO()
    csv_writer = csv.writer(csv_buffer)
    csv_writer.writerow(["X", "Y", "Label"])
    for point, label in zip(points, labels):
        csv_writer.writerow([point[0], point[1], label_list[label]])

    # Convert CSV buffer to downloadable file
    csv_data = csv_buffer.getvalue().encode('utf-8')

    # Save CSV data to file
    csv_data = csv_buffer.getvalue()
    csv_filename = f"{ANN_DIR}/{file_name}.csv"
    Path(ANN_DIR).mkdir(parents=True, exist_ok=True)
    with open(csv_filename, "w", encoding="utf-8") as csv_file:
        csv_file.write(csv_data)

    # **Generate the Annotation Report**
    class_counts = {label: 0 for label in label_list}
    for label in labels:
        class_counts[label_list[label]] += 1

    total = sum(class_counts.values())

    if total == 0:
        total = -1

    # Generamos las líneas del reporte dinámicamente
    lineas_clases = []
    for label in label_list:
        cantidad = class_counts[label]
        porcentaje = 100 * cantidad / total if total > 0 else 0
        lineas_clases.append(f"        {label}: | {cantidad} | {porcentaje:.1f}% |")
    
    detalle_clases = "\n".join(lineas_clases)

    report_content = f"""
    Reporte de anotación
    ==================
    Nombre de la imagen: {file_name}
    Fecha y hora: {pd.Timestamp.now(tz='America/Sao_Paulo').strftime('%Y-%m-%d %H:%M:%S')}
    
    Cantidad total de elementos: {total if total > 0 else 0}
    
    Número de elementos por clase:
    {detalle_clases}
    """

    # Create file-like object to download the report
    report_buffer = io.StringIO()
    report_buffer.write(report_content)
    report_data = report_buffer.getvalue()

    # Save report to file
    report_filename = f"{REPORT_DIR}/{file_name}.txt"
    Path(REPORT_DIR).mkdir(parents=True, exist_ok=True)
    with open(report_filename, "w", encoding="utf-8") as report_file:
        report_file.write(report_content)

    session_state['csv_data'] = csv_data
    session_state['report_data'] = report_data


def update_annotations(new_labels, all_points, all_labels, session_state):

    patch_points = []

    # Add new points
    for v in new_labels:
        x, y = v['point']

        x = int(x)
        y = int(y)

        label_id = v['label_id']
        patch_points.append([x, y])

        point_tuple = (x, y)

        # Agregamos el punto si es nuevo y, en cualquier caso, actualizamos su
        # label para soportar la reclasificación masiva por zona.
        all_points.add(point_tuple)
        all_labels[point_tuple] = label_id  # Store/refresh the label for this point

    # Remove points
    removed_points = []
    for global_point in all_points:
        x, y = global_point

        remove_flag = True

        for patch_point in patch_points:

            x_patch, y_patch = patch_point

            nequal_flag = not ( (x == x_patch) and (y == y_patch) )

            remove_flag = remove_flag and nequal_flag

        if remove_flag:
            removed_points.append(global_point)


    for removed_point in removed_points:
        all_points.remove(removed_point)
        del all_labels[removed_point]  # Remove the corresponding label

    session_state['all_points'] = all_points
    session_state['all_labels'] = all_labels

    return all_points, all_labels


def update_ann_image(session_state, all_points, all_labels, image):
    """
    Overlays points on the image with colors corresponding to their labels 
    and stores the result in the session state for display and download.

    Args:
        session_state: dict containing `all_points` and `all_labels`.
            - `all_points`: List of tuples representing points (x, y).
            - `all_labels`: Dictionary mapping points to labels.
        image: PIL.Image object representing the base image.
    """

    # Create a drawable image
    ann_image = image.copy().convert("RGB")
    ann_image.info.pop("icc_profile", None)
    draw = ImageDraw.Draw(ann_image)

    # Draw each point with the corresponding color
    point_radius = min(image.size) * 0.01  # 1% of the smaller dimension of the image
    for point in all_points:
        x, y = point
        label = all_labels.get(point, "default")  # Get the label for the point
        color = label_colors.get(label, (255, 255, 255))  # Default to white if label not found

        # Draw the point as a filled circle
        draw.ellipse(
            [(x - point_radius, y - point_radius), (x + point_radius, y + point_radius)],
            outline=color,
            width= int(point_radius * 3 / 5),
        )

    # Convert the annotated image to a downloadable JPEG format
    image_buffer = io.BytesIO()
    ann_image.save(image_buffer, format="PNG")
    image_buffer.seek(0)

    # Store the annotated image
    session_state['ann_image'] = image_buffer

def generate_json_export(all_points, all_labels):
    coords = []
    for point in all_points:
        x, y = point
        label_str = label_list[all_labels[point]]
        coords.append({
            "x": x,
            "y": y,
            "label": label_str
        })
        
    json_salida = {
        "status": "validado",
        "result": {
            "resultado": {
                "coordinates": coords
            }
        }
    }
    return json.dumps(json_salida, indent=4).encode('utf-8')

def recover_session(session_state, all_points, all_labels, image, file_name):

    session_state['all_points'] = all_points 
    session_state['all_labels'] = all_labels 

    update_patch_data(session_state, all_points, all_labels)
    update_results(session_state, all_points, all_labels, file_name)
    update_ann_image(session_state, all_points, all_labels, image)


def check_latest_session_log(log_path=LOG_FILE):
    try:
        with open(log_path, 'r', encoding='utf-8') as file:
            contents = file.read()

        return contents

    except FileNotFoundError:
        return "NoImage"
    except Exception as e:
        return "NoImage"


def store_latest_session_log(file_name, log_path=LOG_FILE):
    try:
        with open(log_path, 'w', encoding='utf-8') as file:
            file.write(file_name)
    except Exception as e:
        print(f"An error occurred: {e}")


def check_files(image_file_name, folder_path):
    """
    Checks if a file (without its extension) exists in the specified folder.

    Args:
        image_file_name (str): The name of the file to check (without extension).
        folder_path (str): The path of the folder to search in. Default is "/path/to/your/folder".

    Returns:
        bool: True if the file (ignoring extensions) exists, False otherwise.
    """
    # Normalize the file name to search (strip extension if any)
    image_file_base = os.path.splitext(image_file_name)[0]

    # List all files in the folder without their extensions
    file_names_in_folder = [
        os.path.splitext(f)[0]
        for f in os.listdir(folder_path)
        if os.path.isfile(os.path.join(folder_path, f))
    ]

    # Check if the file exists (case-sensitive)
    return image_file_base in file_names_in_folder


def read_results_from_csv(csv_filename):
    """
    Reads the contents of a CSV file created by the `update_results` function
    and extracts all_points and all_labels.

    Args:
        csv_filename (str): Path to the CSV file to read.

    Returns:
        tuple: A tuple containing:
            - all_points (list of tuples): List of points [(x1, y1), (x2, y2), ...].
            - all_labels (list): List of labels corresponding to each point.
    """
    all_points = set()
    all_labels = {}

    try:
        with open(csv_filename, mode="r", encoding="utf-8") as csv_file:
            csv_reader = csv.DictReader(csv_file)  # Read CSV with headers
            for row in csv_reader:
                # Extract X, Y, and Label, and reconstruct all_points and all_labels
                x = int(row["X"])
                y = int(row["Y"])
                label_id = label_list.index(row["Label"])
                point_tuple = (x, y)

                all_points.add(point_tuple)
                all_labels[point_tuple] = label_id  # Store the label for this point

    except FileNotFoundError:
        print(f"Error: File '{csv_filename}' not found.")
    except Exception as e:
        print(f"Error reading the file: {e}")
    
    return all_points, all_labels  


def handle_new_image(session_state, image, image_file_name, img_path):
    # We update the name of the current image
    session_state['image_file_name'] = image_file_name
    
    # IMPORTANTE: Avisamos que para esta nueva imagen aún no se cargó un JSON
    session_state['json_loaded'] = False 

    # We check if the image was previously annotated
    result = check_files(image_file_name, IMAGE_DIR)

    if result: # Image already saved — try to recover CSV annotations
        base_name = os.path.splitext(image_file_name)[0]
        csv_file_name = f"{ANN_DIR}/{base_name}.csv"
        if os.path.exists(csv_file_name):
            all_points, all_labels = read_results_from_csv(csv_file_name)
            recover_session(session_state, all_points, all_labels, image, base_name)
        else:
            # Image exists but no CSV yet (first annotation via JSON upload).
            init_session(session_state)

    else: # We store a backup of the image
        Path(img_path).parent.mkdir(parents=True, exist_ok=True)
        
        # Convertir a RGB si la imagen tiene canal alfa (RGBA) o paleta (P)
        if image.mode in ("RGBA", "P"):
            image = image.convert("RGB")
            
        image.save(img_path)
        init_session(session_state)

    # We log the name of the image for session backups
    store_latest_session_log(image_file_name)


def image_ann(session_state):

    st.sidebar.header("Seleccionar zoom")
    with st.sidebar:
        zoom = st.number_input(
            "Zoom", 
            min_value=1, 
            max_value=4, 
            value=1, 
            step=1
        )            

    # Sidebar content
    st.sidebar.header("Anotación de imágenes")
    with st.sidebar:
        session_state['action'] = st.selectbox("Acción:", actions)
        session_state['label'] = st.selectbox("Clase:", label_list)
            
        st.sidebar.subheader("Colores de las clases:")
        col1, col2 = st.columns(2)
        for idx, label in enumerate(label_list):
            color = label_colors[idx]
            if idx % 2 == 0:
                col1.markdown(f"<span style='color:rgb{color}'>{label}</span>", unsafe_allow_html=True)
            else:
                col2.markdown(f"<span style='color:rgb{color}'>{label}</span>", unsafe_allow_html=True)


    image, image_file_name, img_path, uploaded_json = get_image()

    if image_file_name is not None:

        # Check if a new image is uploaded
        if 'image_file_name' not in session_state or session_state['image_file_name'] != image_file_name:
            delete_previous_files()
            handle_new_image(session_state, image, image_file_name, img_path)

        # Cargamos las inferencias del JSON una sola vez por imagen. handle_new_image
        # ya preparó el lienzo, así que ahora volcamos los puntos al session_state.
        if uploaded_json is not None and not session_state.get('json_loaded', False):
            all_points, all_labels = load_annotations_from_json(uploaded_json)
            base_name = os.path.splitext(image_file_name)[0]
            recover_session(session_state, all_points, all_labels, image, base_name)
            session_state['json_loaded'] = True
            st.rerun()  # Redibujamos de inmediato para que los puntos aparezcan

        try:
            all_points = session_state['all_points']
            all_labels = session_state['all_labels']

            # Translate the selected action into the React component mode
            action = session_state['action']
            mode = ACTION_MODES.get(action, 'Transform')


        # User got disconnected - We recover the previous session
        except KeyError:
            base_name = os.path.splitext(image_file_name)[0]
            csv_file_name = f"{ANN_DIR}/{base_name}.csv"
            all_points, all_labels = read_results_from_csv(csv_file_name)
            recover_session(session_state, all_points, all_labels, image, base_name)

            mode  = 'Transform'


        update_patch_data(session_state, all_points, all_labels)

        # Cuando el JSON acaba de cargarse usamos una key distinta para forzar el
        # re-montaje del iframe de React. Esto hace que useState() se reinicialice
        # con los puntos correctos; sin este cambio de key el componente mantiene
        # su estado vacío anterior y no muestra los puntos del JSON.
        component_key = f"{img_path}__json" if session_state.get('json_loaded', False) else img_path

        # Use pointdet to annotate the image
        new_labels = pointdet(
            image_path=img_path,
            label_list=label_list,
            points=session_state['points'],
            labels=session_state['labels'],
            width=image.size[0],
            height=image.size[1],
            use_space=True,
            key=component_key,
            mode=mode,
            label=session_state['label'],
            point_width=5,
            zoom=zoom,
            label_colors=list(label_colors.values())
        )
        
        # Update points and labels in session state if any changes are made
        if new_labels is not None:

            # Incorporate the new labels
            all_points, all_labels = update_annotations(new_labels, all_points, all_labels, session_state)

            # Update results
            base_name = os.path.splitext(image_file_name)[0]
            update_results(session_state, all_points, all_labels, base_name)
            update_ann_image(session_state, all_points, all_labels, image)



    # Download results
    if 'image_file_name' in session_state:
        st.sidebar.header("Resultados")
        with st.sidebar:
            image_name = os.path.splitext(session_state['image_file_name'])[0]
            
            json_data = generate_json_export(session_state['all_points'], session_state['all_labels'])
            st.download_button(
                label="Descargar JSON Corregido",
                data=json_data,
                file_name=f"{image_name}_corrected.json",
                mime="application/json",
                type="primary"
            )
            
            # **Download Button** - CSV Annotations
            st.download_button(
                label="Descargar anotaciones (CSV)",
                data=session_state['csv_data'],
                file_name=f"{image_name}.csv",
                mime="text/csv"
            )

            # **2nd Download Button** - Annotation Report
            st.download_button(
                label="Descargar reporte (txt)",
                data=session_state['report_data'],
                file_name=f'{image_name}.txt',
                mime='text/plain'
            )

            # **3rd Download Button** - Annotated Image
            st.download_button(
                label="Descargar imagen anotada (png)",
                data=session_state['ann_image'],
                file_name=f'{image_name}_annotated.png',
                mime='image/png'
            )
            
def delete_previous_files(except_file_name=None, keep_recent=2):
    """
    Deletes previous files in specified directories, keeping a specified number of recent files.
    Args:
        except_file_name (str, optional): The base name of a file to exclude from deletion. Defaults to None.
        keep_recent (int, optional): The number of recent files to keep in each directory. Defaults to 2.
    This function performs the following steps:
    1. Identifies the most recent image files in the IMAGE_DIR directory.
    2. Identifies the corresponding CSV annotation files in the ANN_DIR directory and report files in the REPORT_DIR directory.
    3. Deletes older image files, annotation files, and report files, except for the specified number of recent files and any file with a base name matching `except_file_name`.
    Note:
        The directories IMAGE_DIR, ANN_DIR, and REPORT_DIR should be defined globally.
    """
    
    def should_delete(file_path, except_file_name, recent_files):
        if except_file_name is None:
            return file_path not in recent_files
        base_name = os.path.splitext(os.path.basename(file_path))[0]
        return base_name != except_file_name and file_path not in recent_files

    def get_recent_files(directory, pattern, keep_recent):
        files = glob.glob(f"{directory}/{pattern}")
        files.sort(key=os.path.getmtime, reverse=True)
        return files[:keep_recent]

    # Get recent image files to keep
    recent_image_files = get_recent_files(IMAGE_DIR, "*", keep_recent)
    recent_image_basenames = [os.path.splitext(os.path.basename(f))[0] for f in recent_image_files]

    # Get corresponding recent CSV and report files
    recent_csv_files = [f"{ANN_DIR}/{basename}.csv" for basename in recent_image_basenames]
    recent_report_files = [f"{REPORT_DIR}/{basename}.txt" for basename in recent_image_basenames]

    # previous images
    for file_path in glob.glob(f"{IMAGE_DIR}/*"):
        if should_delete(file_path, except_file_name, recent_image_files):
            os.remove(file_path)

    # previous annotations
    for file_path in glob.glob(f"{ANN_DIR}/*.csv"):
        if should_delete(file_path, except_file_name, recent_csv_files):
            os.remove(file_path)

    # previous reports
    for file_path in glob.glob(f"{REPORT_DIR}/*.txt"):
        if should_delete(file_path, except_file_name, recent_report_files):
            os.remove(file_path)
