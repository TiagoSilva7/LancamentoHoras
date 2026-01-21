from flask import Flask, render_template, request, redirect, url_for, send_file, jsonify
from datetime import datetime, timedelta, date
from io import BytesIO
import calendar
import os
import sqlite3
import sys
import threading
import webbrowser
import zipfile
from werkzeug.utils import secure_filename


# Ajusta diretórios para funcionar tanto em modo normal quanto empacotado (PyInstaller)
if getattr(sys, "frozen", False):
    # Quando empacotado em um .exe, os recursos (templates, etc.) vão para _MEIPASS
    RESOURCE_DIR = getattr(sys, "_MEIPASS", os.path.abspath(os.path.dirname(sys.executable)))
    APP_DIR = os.path.abspath(os.path.dirname(sys.executable))
else:
    RESOURCE_DIR = os.path.abspath(os.path.dirname(__file__))
    APP_DIR = RESOURCE_DIR

TEMPLATES_DIR = os.path.join(RESOURCE_DIR, "templates")

app = Flask(__name__, template_folder=TEMPLATES_DIR)

BASE_DIR = APP_DIR
UPLOAD_FOLDER = os.path.join(BASE_DIR, "uploads")
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

DB_PATH = os.path.join(BASE_DIR, "horas.db")

ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "gif", "bmp", "tiff"}


def allowed_file(filename: str) -> bool:
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


def get_db_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    """Cria as tabelas básicas para guardar o histórico de horas, se ainda não existirem."""
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS atividades (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ano INTEGER,
            mes INTEGER,
            dia INTEGER,
            data_iso TEXT,
            mantis TEXT,
            inicio TEXT,
            fim TEXT,
            descricao TEXT,
            criado_em TEXT,
            atualizado_em TEXT
        )
        """
    )
    conn.commit()
    conn.close()

@app.route('/home')
def home():
    return render_template('index.html')

@app.route('/')
def index():
    # Filtros de ano e mês, com limites para evitar lançamentos muito antigos ou muito futuros
    agora = datetime.now()
    ano_atual = agora.year
    min_ano = 2026
    max_ano = max(ano_atual + 1, min_ano + 1)

    try:
        ano = int(request.args.get('ano', ano_atual))
    except (TypeError, ValueError):
        ano = ano_atual

    # Garante que o ano fique dentro do intervalo permitido
    if ano < min_ano:
        ano = min_ano
    if ano > max_ano:
        ano = max_ano

    try:
        mes = int(request.args.get('mes', agora.month))
    except (TypeError, ValueError):
        mes = agora.month

    dias_no_mes = calendar.monthrange(ano, mes)[1]
    dias = []
    for dia in range(1, dias_no_mes + 1):
        data = datetime(ano, mes, dia)
        is_weekend = data.weekday() >= 5
        dias.append({
            'dia': dia,
            'data': data.strftime('%Y-%m-%d'),
            'is_weekend': is_weekend
        })
    return render_template('controle_horas.html', ano=ano, mes=mes, dias=dias, min_ano=min_ano, max_ano=max_ano)


@app.route('/mantis/upload', methods=['POST'])
def upload_mantis_images():
    mantis_id = request.form.get('mantis_id', '').strip()
    data_atividade = request.form.get('data_atividade', '').strip()  # formato esperado: YYYY-MM-DD
    hora_inicio = request.form.get('inicio', '').strip()
    hora_fim = request.form.get('fim', '').strip()
    if not mantis_id:
        # Em chamadas via fetch retornamos JSON de erro
        if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
            return jsonify({'ok': False, 'error': 'mantis_id obrigatório'}), 400
        return redirect(url_for('index'))

    files = request.files.getlist('images')
    if not files:
        if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
            return jsonify({'ok': False, 'error': 'Nenhum arquivo enviado'}), 400
        return redirect(url_for('index'))

    mantis_folder = os.path.join(UPLOAD_FOLDER, mantis_id)
    os.makedirs(mantis_folder, exist_ok=True)

    # Monta um prefixo com data e horário (para atrelar a imagem à atividade específica)
    data_prefix = ''
    try:
        if data_atividade:
            # 'YYYY-MM-DD' -> 'YYYYMMDD'
            data_prefix = data_atividade.replace('-', '')
    except Exception:
        data_prefix = ''

    def _norm_hora(h: str) -> str:
        h = (h or '').replace(':', '')
        return h[:4]

    inicio_prefix = _norm_hora(hora_inicio)
    fim_prefix = _norm_hora(hora_fim)

    attachments_info = []
    for file in files:
        if file and allowed_file(file.filename):
            filename = secure_filename(file.filename)
            # Prefixo opcional: DATA_INICIO_FIM__nome.ext
            prefix_parts = []
            if data_prefix:
                prefix_parts.append(data_prefix)
            if inicio_prefix or fim_prefix:
                prefix_parts.append(f"{inicio_prefix}_{fim_prefix}")
            if prefix_parts:
                filename = f"{'_'.join(prefix_parts)}__{filename}"

            # Evita sobrescrever arquivos com mesmo nome
            final_path = os.path.join(mantis_folder, filename)
            base, ext = os.path.splitext(filename)
            counter = 1
            while os.path.exists(final_path):
                filename = f"{base}_{counter}{ext}"
                final_path = os.path.join(mantis_folder, filename)
                counter += 1
            file.save(final_path)
            attachments_info.append({
                'mantis_id': mantis_id,
                'stored_name': filename,
                'original_name': file.filename
            })

    if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        return jsonify({'ok': True, 'mantis_id': mantis_id, 'attachments': attachments_info})

    return redirect(url_for('index'))


@app.route('/mantis/<mantis_id>/pdf')
def generate_mantis_pdf(mantis_id: str):
    mantis_id = mantis_id.strip()
    mantis_folder = os.path.join(UPLOAD_FOLDER, mantis_id)

    if not os.path.isdir(mantis_folder):
        return "Nenhuma imagem encontrada para este mantis.", 404

    # Coleta apenas arquivos de imagem permitidos
    image_paths = []
    for name in sorted(os.listdir(mantis_folder)):
        if allowed_file(name):
            image_paths.append(os.path.join(mantis_folder, name))

    if not image_paths:
        return "Nenhuma imagem válida encontrada para este mantis.", 404

    try:
        from PIL import Image
    except ImportError:
        return "Dependência Pillow não instalada. Adicione 'pillow' ao requirements.txt e instale.", 500

    images = []
    for path in image_paths:
        img = Image.open(path)
        if img.mode != "RGB":
            img = img.convert("RGB")
        images.append(img)

    first, *rest = images
    pdf_bytes = BytesIO()
    first.save(pdf_bytes, format="PDF", save_all=True, append_images=rest)
    pdf_bytes.seek(0)

    filename = f"mantis_{mantis_id}.pdf"
    return send_file(pdf_bytes, as_attachment=True, download_name=filename, mimetype="application/pdf")


@app.route('/mantis/pdf', methods=['GET', 'POST'])
def mantis_pdf_page():
    mantis_ids = []
    if os.path.isdir(UPLOAD_FOLDER):
        for name in os.listdir(UPLOAD_FOLDER):
            path = os.path.join(UPLOAD_FOLDER, name)
            if os.path.isdir(path):
                mantis_ids.append(name)
    mantis_ids.sort()

    if request.method == 'POST':
        mantis_id = request.form.get('mantis_id', '').strip()
        if not mantis_id:
            return render_template('mantis_pdf.html', mantis_ids=mantis_ids, erro='Selecione um mantis.')
        return redirect(url_for('generate_mantis_pdf', mantis_id=mantis_id))

    return render_template('mantis_pdf.html', mantis_ids=mantis_ids)


@app.route('/mantis/pdf/from-data', methods=['POST'])
def generate_mantis_pdf_from_data():
    data = request.get_json(silent=True) or {}
    mantis_id = (data.get('mantis_id') or '').strip()
    atividades = data.get('atividades') or []

    # Ano e mês são opcionais; usados para formatar a data e, se necessário,
    # buscar atividades já gravadas no histórico (SQLite)
    ano = data.get('ano')
    mes = data.get('mes')

    if not mantis_id:
        return jsonify({'error': 'Mantis não informado.'}), 400

    from_db = False

    # Se não vieram atividades do front, tenta buscar no banco pelo par ano/mês/mantis
    if not atividades and isinstance(ano, int) and isinstance(mes, int):
        try:
            conn = get_db_connection()
            cur = conn.cursor()
            cur.execute(
                """
                SELECT dia, inicio, fim, descricao
                  FROM atividades
                 WHERE mantis = ? AND ano = ? AND mes = ?
                 ORDER BY dia, inicio
                """,
                (mantis_id, ano, mes),
            )
            rows = cur.fetchall()
            conn.close()
            for r in rows:
                atividades.append(
                    {
                        'dia': r['dia'],
                        'inicio': r['inicio'] or '',
                        'fim': r['fim'] or '',
                        'descricao': r['descricao'] or '',
                    }
                )
            if atividades:
                from_db = True
        except Exception:
            # Se a leitura falhar, segue o fluxo normal e dará erro mais abaixo
            pass

    # Se mesmo assim não houver atividades, não há o que gerar
    if not atividades:
        return jsonify({'error': 'Nenhuma atividade encontrada para este mantis/ano/mês.'}), 404

    # Persiste as atividades no banco para permitir histórico/regerar PDFs no futuro
    # Somente quando os dados vierem do front (para não duplicar registros já salvos)
    if not from_db:
        try:
            conn = get_db_connection()
            cur = conn.cursor()
            # Se ano/mes foram informados, sobrescreve o conjunto desse mantis nesse período
            if isinstance(ano, int) and isinstance(mes, int):
                cur.execute(
                    "DELETE FROM atividades WHERE mantis = ? AND ano = ? AND mes = ?",
                    (mantis_id, ano, mes),
                )
            agora = datetime.utcnow().isoformat(timespec="seconds")
            for ativ in atividades:
                dia_val = ativ.get('dia')
                try:
                    dia_int = int(dia_val)
                except (TypeError, ValueError):
                    dia_int = None
                inicio_val = (ativ.get('inicio') or '').strip()
                fim_val = (ativ.get('fim') or '').strip()
                desc_val = (ativ.get('descricao') or '').strip()
                data_iso = None
                if isinstance(ano, int) and isinstance(mes, int) and isinstance(dia_int, int):
                    try:
                        data_iso = date(ano, mes, dia_int).isoformat()
                    except Exception:
                        data_iso = None
                cur.execute(
                    """
                    INSERT INTO atividades (ano, mes, dia, data_iso, mantis, inicio, fim, descricao, criado_em, atualizado_em)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (ano, mes, dia_int, data_iso, mantis_id, inicio_val, fim_val, desc_val, agora, agora),
                )
            conn.commit()
            conn.close()
        except Exception:
            # Em caso de falha no banco, segue gerando o PDF normalmente
            pass

    try:
        from PIL import Image, ImageDraw, ImageFont
    except ImportError:
        return jsonify({'error': "Dependência Pillow não instalada. Adicione 'pillow' ao requirements.txt e instale."}), 500

    # Usa a mesma rotina para montar o PDF em memória
    pdf_bytes = build_mantis_pdf_bytes(mantis_id, atividades, ano=ano, mes=mes, Image=Image, ImageDraw=ImageDraw, ImageFont=ImageFont)

    filename = f"mantis_{mantis_id}_relatorio.pdf"
    return send_file(pdf_bytes, as_attachment=True, download_name=filename, mimetype='application/pdf')


def build_mantis_pdf_bytes(mantis_id: str, atividades, ano=None, mes=None, Image=None, ImageDraw=None, ImageFont=None) -> BytesIO:
    """Gera o conteúdo PDF em memória para um mantis específico.

    Recebe a lista de atividades já preparada (carregada do front ou do banco).
    """
    # Importação preguiçosa caso não tenham sido injetados (uso fora da rota principal)
    if Image is None or ImageDraw is None or ImageFont is None:
        try:
            from PIL import Image as _Image, ImageDraw as _ImageDraw, ImageFont as _ImageFont
        except ImportError:
            raise RuntimeError("Pillow não instalada")
        Image, ImageDraw, ImageFont = _Image, _ImageDraw, _ImageFont

    # Página em branco com texto (A4 aproximado, maior resolução para melhor nitidez)
    # 2480x3508 ~ A4 em ~300 DPI
    page_width, page_height = 2480, 3508
    first_page = Image.new('RGB', (page_width, page_height), 'white')
    draw = ImageDraw.Draw(first_page)

    # Fonte TrueType para melhor qualidade e acentuação, com fallback para a padrão
    try:
        font = ImageFont.truetype("arial.ttf", 28)
    except Exception:
        try:
            font = ImageFont.truetype("DejaVuSans.ttf", 28)
        except Exception:
            font = ImageFont.load_default()

    # Calcula total de horas gastas nas atividades do mantis
    def _minutos(h: str | None) -> int | None:
        if not h:
            return None
        try:
            partes = h.split(":")
            if len(partes) != 2:
                return None
            hi = int(partes[0])
            mi = int(partes[1])
            if hi < 0 or hi > 23 or mi < 0 or mi > 59:
                return None
            return hi * 60 + mi
        except Exception:
            return None

    total_minutos = 0
    for ativ in atividades:
        inicio_raw = ativ.get('inicio') or ''
        fim_raw = ativ.get('fim') or ''
        mi_ini = _minutos(inicio_raw)
        mi_fim = _minutos(fim_raw)
        if mi_ini is None or mi_fim is None:
            continue
        diff = mi_fim - mi_ini
        if diff > 0:
            total_minutos += diff

    total_horas_str = None
    if total_minutos > 0:
        total_horas = total_minutos / 60.0
        if abs(total_horas - round(total_horas)) < 1e-6:
            # Inteiro: formata com 2 dígitos (ex.: 05 Hrs, 10 Hrs)
            total_horas_str = f"{int(round(total_horas)):02d} Hrs"
        else:
            # Não inteiro: mantém duas casas decimais
            total_horas_str = f"{total_horas:.2f} Hrs"

    linhas = []
    if total_horas_str:
        linhas.append(f"Mantis: {mantis_id} - {total_horas_str}")
    else:
        linhas.append(f"Mantis: {mantis_id}")
    linhas.append("")
    linhas.append("Atividades:")

    # Guarda dados das atividades juntamente com a "chave" usada para localizar as imagens
    atividades_info = []

    def _norm_hora(h: str) -> str:
        h = (h or '').replace(":", "")
        return h[:4]

    for ativ in atividades:
        dia = ativ.get('dia')
        inicio = ativ.get('inicio') or ''
        fim = ativ.get('fim') or ''
        desc = ativ.get('descricao') or ''
        try:
            dia_int = int(dia)
        except (TypeError, ValueError):
            dia_int = dia
        # Formato de data para exibição: dd/mm/yyyy (se ano/mês informados)
        data_str = None
        try:
            if ano and mes and isinstance(ano, int) and isinstance(mes, int) and isinstance(dia_int, int):
                data_str = f"{dia_int:02d}/{int(mes):02d}/{int(ano)}"
        except Exception:
            data_str = None
        if not data_str:
            data_str = f"{dia_int}"

        # Chave usada para atrelar imagens a esta atividade (DATA_INICIO_FIM)
        chave = None
        try:
            if ano and mes and isinstance(ano, int) and isinstance(mes, int) and isinstance(dia_int, int):
                data_key = f"{int(ano):04d}{int(mes):02d}{int(dia_int):02d}"
                inicio_key = _norm_hora(inicio)
                fim_key = _norm_hora(fim)
                chave = f"{data_key}_{inicio_key}_{fim_key}"
        except Exception:
            chave = None

        atividades_info.append({
            'dia_int': dia_int,
            'data_str': data_str,
            'inicio': inicio,
            'fim': fim,
            'descricao': desc,
            'chave': chave,
        })

        # Linha com data e horário, ex: Dia: 01/01/2026   09:00 - 10:00
        linhas.append(f"Dia: {data_str}   {inicio} - {fim}")
        # Linha seguinte com a descrição da atividade (acentuação correta)
        if desc:
            linhas.append(f"  Descrição da atividade: {desc}")
        linhas.append("")

    texto = "\n".join(linhas)
    margem_x = 80
    margem_y = 80
    draw.multiline_text((margem_x, margem_y), texto, fill=(0, 0, 0), font=font)

    # Monta lista de páginas (primeira com texto + imagens inseridas na própria página)
    pages = [first_page]
    current_page = first_page

    # Estima altura de texto já usado de acordo com a fonte
    try:
        _, linha_altura = font.getsize("Ag")
    except Exception:
        linha_altura = 24
    texto_altura = linha_altura * len(linhas)
    # Dá um espaço maior entre o texto e a primeira imagem
    y_pos = margem_y + texto_altura + 80

    mantis_folder = os.path.join(UPLOAD_FOLDER, mantis_id)
    imagens_por_chave = {}
    if os.path.isdir(mantis_folder):
        for name in sorted(os.listdir(mantis_folder)):
            if not allowed_file(name):
                continue
            path = os.path.join(mantis_folder, name)
            try:
                # Espera nomes no formato PREFIXO__arquivo.ext, onde PREFIXO = DATA_INICIO_FIM
                prefixo = name.split("__", 1)[0]
                img = Image.open(path)
                if img.mode != 'RGB':
                    img = img.convert('RGB')
                imagens_por_chave.setdefault(prefixo, []).append(img)
            except Exception:
                continue

    # Para cada atividade, insere apenas as imagens com a chave correspondente
    for info in atividades_info:
        chave = info.get('chave')
        if not chave:
            continue
        imgs = imagens_por_chave.get(chave) or []
        for img in imgs:
            max_w = page_width - 2 * margem_x
            escala = min(max_w / img.width, 1.0)
            new_w = int(img.width * escala)
            new_h = int(img.height * escala)

            # Nova página se não couber na atual
            if y_pos + new_h > page_height - margem_y:
                current_page = Image.new('RGB', (page_width, page_height), 'white')
                pages.append(current_page)
                y_pos = margem_y

            # Usa redimensionamento de alta qualidade para melhorar nitidez no PDF
            img_redim = img.resize((new_w, new_h), resample=Image.LANCZOS)
            current_page.paste(img_redim, (margem_x, y_pos))
            y_pos += new_h + 10

    pdf_bytes = BytesIO()
    if len(pages) > 1:
        pages[0].save(pdf_bytes, format='PDF', save_all=True, append_images=pages[1:])
    else:
        pages[0].save(pdf_bytes, format='PDF')
    pdf_bytes.seek(0)
    return pdf_bytes


@app.route('/mantis/pdf/batch', methods=['POST'])
def generate_mantis_pdf_batch():
    """Gera um ZIP contendo um PDF por mantis informado.

    Espera JSON no formato:
    {
      "ano": 2026,
      "mes": 1,
      "mantis_list": [
          {"mantis_id": "123", "atividades": [...]},
          {"mantis_id": "456", "atividades": [...]}
      ]
    }
    """
    data = request.get_json(silent=True) or {}
    ano = data.get('ano')
    mes = data.get('mes')
    mantis_list = data.get('mantis_list') or []

    if not isinstance(ano, int) or not isinstance(mes, int):
        return jsonify({'error': 'Ano e mês são obrigatórios e devem ser inteiros.'}), 400
    if not mantis_list:
        return jsonify({'error': 'Nenhum mantis informado.'}), 400

    try:
        from PIL import Image, ImageDraw, ImageFont
    except ImportError:
        return jsonify({'error': "Dependência Pillow não instalada. Adicione 'pillow' ao requirements.txt e instale."}), 500

    zip_buffer = BytesIO()
    with zipfile.ZipFile(zip_buffer, mode='w', compression=zipfile.ZIP_DEFLATED) as zf:
        for item in mantis_list:
            mantis_id = (item.get('mantis_id') or '').strip()
            if not mantis_id:
                continue

            atividades = item.get('atividades') or []
            from_db = False

            # Se não vieram atividades desse mantis, tenta buscar no banco
            if not atividades:
                try:
                    conn = get_db_connection()
                    cur = conn.cursor()
                    cur.execute(
                        """
                        SELECT dia, inicio, fim, descricao
                          FROM atividades
                         WHERE mantis = ? AND ano = ? AND mes = ?
                         ORDER BY dia, inicio
                        """,
                        (mantis_id, ano, mes),
                    )
                    rows = cur.fetchall()
                    conn.close()
                    for r in rows:
                        atividades.append(
                            {
                                'dia': r['dia'],
                                'inicio': r['inicio'] or '',
                                'fim': r['fim'] or '',
                                'descricao': r['descricao'] or '',
                            }
                        )
                    if atividades:
                        from_db = True
                except Exception:
                    pass

            # Se ainda não houver atividades, simplesmente pula esse mantis
            if not atividades:
                continue

            # Persiste no banco somente se as atividades vieram do front
            if not from_db:
                try:
                    conn = get_db_connection()
                    cur = conn.cursor()
                    cur.execute(
                        "DELETE FROM atividades WHERE mantis = ? AND ano = ? AND mes = ?",
                        (mantis_id, ano, mes),
                    )
                    agora = datetime.utcnow().isoformat(timespec="seconds")
                    for ativ in atividades:
                        dia_val = ativ.get('dia')
                        try:
                            dia_int = int(dia_val)
                        except (TypeError, ValueError):
                            dia_int = None
                        inicio_val = (ativ.get('inicio') or '').strip()
                        fim_val = (ativ.get('fim') or '').strip()
                        desc_val = (ativ.get('descricao') or '').strip()
                        data_iso = None
                        if isinstance(dia_int, int):
                            try:
                                data_iso = date(ano, mes, dia_int).isoformat()
                            except Exception:
                                data_iso = None
                        cur.execute(
                            """
                            INSERT INTO atividades (ano, mes, dia, data_iso, mantis, inicio, fim, descricao, criado_em, atualizado_em)
                            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                            """,
                            (ano, mes, dia_int, data_iso, mantis_id, inicio_val, fim_val, desc_val, agora, agora),
                        )
                    conn.commit()
                    conn.close()
                except Exception:
                    pass

            # Gera o PDF em memória e adiciona ao ZIP
            try:
                pdf_bytes = build_mantis_pdf_bytes(mantis_id, atividades, ano=ano, mes=mes, Image=Image, ImageDraw=ImageDraw, ImageFont=ImageFont)
            except RuntimeError:
                continue

            pdf_bytes.seek(0)
            pdf_name = f"mantis_{mantis_id}_relatorio.pdf"
            zf.writestr(pdf_name, pdf_bytes.read())

    zip_buffer.seek(0)
    zip_name = f"mantis_pdfs_{ano:04d}_{mes:02d}.zip"
    return send_file(zip_buffer, as_attachment=True, download_name=zip_name, mimetype='application/zip')


@app.route('/mantis/attachment/delete', methods=['POST'])
def delete_mantis_attachment():
    data = request.get_json(silent=True) or {}
    mantis_id = (data.get('mantis_id') or '').strip()
    stored_name = (data.get('stored_name') or '').strip()
    if not mantis_id or not stored_name:
        return jsonify({'ok': False, 'error': 'Parâmetros inválidos'}), 400

    folder = os.path.join(UPLOAD_FOLDER, mantis_id)
    path = os.path.join(folder, stored_name)
    if os.path.isfile(path):
        try:
            os.remove(path)
        except OSError:
            return jsonify({'ok': False, 'error': 'Falha ao remover arquivo'}), 500
        return jsonify({'ok': True})

    return jsonify({'ok': False, 'error': 'Arquivo não encontrado'}), 404


@app.route('/api/atividades/mes', methods=['GET', 'POST'])
def atividades_mes():
    """API para carregar e salvar o espelho de horas de um mês inteiro.

    GET: /api/atividades/mes?ano=YYYY&mes=M
         → retorna lista de atividades gravadas no SQLite.

    POST: JSON { ano, mes, atividades: [{dia, mantis, inicio, fim, descricao}, ...] }
          → sobrescreve as atividades daquele ano/mês.
    """

    if request.method == 'GET':
        try:
            ano = int(request.args.get('ano'))
            mes = int(request.args.get('mes'))
        except (TypeError, ValueError):
            return jsonify({'ok': False, 'error': 'Parâmetros de ano/mês inválidos.'}), 400

        try:
            conn = get_db_connection()
            cur = conn.cursor()
            cur.execute(
                """
                SELECT dia, mantis, inicio, fim, descricao
                  FROM atividades
                 WHERE ano = ? AND mes = ?
                 ORDER BY dia, inicio
                """,
                (ano, mes),
            )
            rows = cur.fetchall()
            conn.close()
        except Exception:
            return jsonify({'ok': False, 'error': 'Falha ao ler atividades.'}), 500

        atividades = []
        for r in rows:
            atividades.append(
                {
                    'dia': r['dia'],
                    'mantis': r['mantis'] or '',
                    'inicio': r['inicio'] or '',
                    'fim': r['fim'] or '',
                    'descricao': r['descricao'] or '',
                }
            )
        return jsonify({'ok': True, 'atividades': atividades})

    # POST - salvar mês inteiro
    data = request.get_json(silent=True) or {}
    ano = data.get('ano')
    mes = data.get('mes')
    atividades = data.get('atividades') or []

    if not isinstance(ano, int) or not isinstance(mes, int):
        return jsonify({'ok': False, 'error': 'Ano e mês devem ser inteiros.'}), 400

    try:
        conn = get_db_connection()
        cur = conn.cursor()
        # Remove tudo daquele ano/mês
        cur.execute("DELETE FROM atividades WHERE ano = ? AND mes = ?", (ano, mes))
        agora = datetime.utcnow().isoformat(timespec="seconds")

        for ativ in atividades:
            dia_val = ativ.get('dia')
            try:
                dia_int = int(dia_val)
            except (TypeError, ValueError):
                dia_int = None

            mantis_val = (ativ.get('mantis') or '').strip()
            inicio_val = (ativ.get('inicio') or '').strip()
            fim_val = (ativ.get('fim') or '').strip()
            desc_val = (ativ.get('descricao') or '').strip()

            # Ignora linhas totalmente vazias
            if not (mantis_val or inicio_val or fim_val or desc_val):
                continue

            data_iso = None
            if isinstance(dia_int, int):
                try:
                    data_iso = date(ano, mes, dia_int).isoformat()
                except Exception:
                    data_iso = None

            cur.execute(
                """
                INSERT INTO atividades (ano, mes, dia, data_iso, mantis, inicio, fim, descricao, criado_em, atualizado_em)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (ano, mes, dia_int, data_iso, mantis_val, inicio_val, fim_val, desc_val, agora, agora),
            )

        conn.commit()
        conn.close()
    except Exception:
        return jsonify({'ok': False, 'error': 'Falha ao salvar atividades.'}), 500

    return jsonify({'ok': True})

if __name__ == '__main__':
    init_db()

    # Quando empacotado em .exe, abre automaticamente o navegador apontando para a aplicação
    if getattr(sys, "frozen", False):
        def _abrir_navegador():
            import time
            time.sleep(1)
            try:
                webbrowser.open('http://127.0.0.1:5000/')
            except Exception:
                pass

        threading.Thread(target=_abrir_navegador, daemon=True).start()
        app.run(debug=False)
    else:
        app.run(debug=True)

