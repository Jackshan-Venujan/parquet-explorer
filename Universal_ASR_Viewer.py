import streamlit as st
import pyarrow.parquet as pq
from pathlib import Path
import pyarrow as pa
from urllib.parse import urlparse, unquote
from threading import RLock
from collections import OrderedDict
from hashlib import sha256
from time import monotonic
from html import escape


class AudioGroupCache:
    """Session-local LRU of decoded audio columns, bounded by bytes and age."""

    def __init__(self, max_bytes=256 * 1024**2, ttl=1800):
        self.max_bytes = max_bytes
        self.ttl = ttl
        self.entries = OrderedDict()
        self.nbytes = 0

    def clear(self):
        self.entries.clear()
        self.nbytes = 0

    def get(self, key):
        now = monotonic()
        for expired in [k for k, (_, created) in self.entries.items() if now - created >= self.ttl]:
            table, _ = self.entries.pop(expired)
            self.nbytes -= table.nbytes
        if key not in self.entries:
            return None
        self.entries.move_to_end(key)
        return self.entries[key][0]

    def put(self, key, table):
        if key in self.entries:
            previous, _ = self.entries.pop(key)
            self.nbytes -= previous.nbytes
        if table.nbytes > self.max_bytes:
            return False
        while self.entries and self.nbytes + table.nbytes > self.max_bytes:
            previous, _ = self.entries.popitem(last=False)[1]
            self.nbytes -= previous.nbytes
        self.entries[key] = (table, monotonic())
        self.nbytes += table.nbytes
        return True


# Listen to standard media events in the app document, including players added
# on later pages. No polling, DOM mutation, or third-party player is needed.
AUDIO_COORDINATOR_JS = """
export default function () {
    const stopOthers = (event) => {
        if (!(event.target instanceof HTMLAudioElement)) return;
        document.querySelectorAll('audio').forEach((player) => {
            if (player !== event.target && !player.paused) player.pause();
        });
    };
    document.addEventListener('play', stopOthers, true);
    return () => document.removeEventListener('play', stopOthers, true);
}
"""


@st.cache_data(ttl=300, show_spinner=False)
def remote_files(link, token):
    from huggingface_hub import HfApi, hf_hub_url

    parsed = urlparse(link)
    if parsed.scheme != 'https' or parsed.hostname != 'huggingface.co':
        raise ValueError('Paste an https://huggingface.co/datasets/... link.')
    parts = parsed.path.strip('/').split('/')
    if len(parts) < 3 or parts[0] != 'datasets':
        raise ValueError('The link must point to a Hugging Face dataset.')
    repo = '/'.join(parts[1:3])
    revision, prefix = 'main', ''
    if len(parts) > 3:
        if len(parts) < 5 or parts[3] not in ('tree', 'blob', 'resolve'):
            raise ValueError('Use a dataset, folder, or Parquet file link.')
        revision = unquote(parts[4])
        prefix = unquote('/'.join(parts[5:])).strip('/')
        if parts[3] in ('blob', 'resolve'):
            if not prefix.lower().endswith('.parquet'):
                raise ValueError('Select a .parquet file link.')
            return [(prefix, hf_hub_url(repo, prefix, repo_type='dataset', revision=revision))]
    files = HfApi(token=token or None).list_repo_files(repo, repo_type='dataset', revision=revision)
    return [(name, hf_hub_url(repo, name, repo_type='dataset', revision=revision))
            for name in sorted(files) if name.lower().endswith('.parquet')
            and (not prefix or name.startswith(prefix + '/'))]


@st.cache_resource(ttl=300, max_entries=8, show_spinner=False)
def open_remote(url, token):
    import fsspec
    from huggingface_hub.utils import build_hf_headers

    # Read requested column chunks in one range request, with small read-ahead.
    # Fixed-size block caches make large audio chunks require many HTTP requests.
    headers = build_hf_headers(token=token or None)
    source = fsspec.open(url, mode='rb', headers=headers, block_size=256 * 1024,
                         cache_type='readahead').open()
    try:
        return pq.ParquetFile(source), RLock()
    except Exception:
        source.close()
        raise

st.set_page_config(page_title='ParquetPeek | Dataset Explorer', page_icon='▦', layout='wide')
audio_coordinator = st.components.v2.component('asr_audio_coordinator', js=AUDIO_COORDINATOR_JS)
audio_coordinator(key='asr_audio_coordinator', height=0)
st.html("""
<style>
    .stMainBlockContainer { padding-top: 2.75rem; }
    .pp-hero {
        position: relative; overflow: hidden; padding: 1.75rem 2rem;
        border: 1px solid rgba(128, 145, 160, .23); border-radius: 18px;
        background: linear-gradient(115deg, rgba(45, 183, 155, .10), rgba(81, 128, 224, .04) 70%);
        margin-bottom: .5rem;
    }
    .pp-brand { display: flex; align-items: center; gap: 1rem; }
    .pp-mark {
        display: grid; grid-template-columns: repeat(2, 9px); gap: 4px;
        padding: 13px; border-radius: 13px; flex-shrink: 0;
        background: rgba(45, 183, 155, .13); border: 1px solid rgba(45, 183, 155, .25);
    }
    .pp-mark span { width: 9px; height: 9px; border-radius: 2px; background: #26a88c; }
    .pp-mark span:last-child { opacity: .4; }
    .pp-eyebrow { font-size: .68rem; font-weight: 650; letter-spacing: .16em; text-transform: uppercase; opacity: .6; }
    .pp-hero h1 {
        margin: .15rem 0 0; padding: 0; font-size: clamp(2rem, 4vw, 2.75rem);
        line-height: 1.15; font-weight: 750; letter-spacing: -.045em; color: inherit;
    }
    .pp-hero p { margin: 1rem 0 1.15rem; font-size: 1rem; line-height: 1.6; opacity: .75; }
    .pp-tags { display: flex; flex-wrap: wrap; gap: .5rem; }
    .pp-tags span {
        font-size: .72rem; font-weight: 500; padding: .3rem .65rem;
        border-radius: 6px; border: 1px solid rgba(128, 145, 160, .23);
    }
    .pp-file {
        display: flex; flex-wrap: wrap; align-items: center; gap: .65rem;
        padding: .65rem 0 .9rem; font-size: .8rem;
    }
    .pp-source { font-weight: 650; white-space: nowrap; }
    .pp-filename { opacity: .65; overflow-wrap: anywhere; min-width: 0; }
    @media (max-width: 640px) {
        .pp-hero { padding: 1.25rem; }
        .stMainBlockContainer { padding-top: 1.75rem; }
    }
</style>
<header class="pp-hero">
    <div class="pp-brand">
        <div class="pp-mark" aria-hidden="true"><span></span><span></span><span></span><span></span></div>
        <div><div class="pp-eyebrow">The dataset explorer</div><h1>ParquetPeek</h1></div>
    </div>
    <p>A closer look at your data. Explore tables, read transcripts, and listen to recordings.</p>
    <div class="pp-tags" aria-label="Supported sources and features">
        <span>Hugging Face</span><span>Local Parquet</span><span>Audio preview</span>
    </div>
</header>
""")
mode = st.sidebar.radio('Dataset source', ['Local files', 'Hugging Face link'])
folder = Path(__file__).parent / 'data'
remote = mode == 'Hugging Face link'
token = ''
read_lock = RLock()
try:
    if remote:
        link = st.sidebar.text_input('Hugging Face dataset, folder, or Parquet link',
                                     placeholder='https://huggingface.co/datasets/owner/dataset')
        token = st.sidebar.text_input('Hugging Face token (optional)', type='password',
                                      help='For private or gated datasets. Your saved HF login is also supported.')
        st.sidebar.caption('Reads remote byte ranges on demand; no full Parquet download to disk. '
                           'A page may require a whole row group, including its audio.')
        if not link.strip():
            st.info('Paste a Hugging Face link to browse its Parquet files.'); st.stop()
        with st.spinner('Finding Parquet files…'):
            files = remote_files(link.strip(), token)
        if not files:
            st.info('No Parquet files found at this dataset or folder.'); st.stop()
        selected = st.sidebar.selectbox('Parquet file', files, format_func=lambda item: item[0])
        path = selected[1]
        with st.spinner('Opening remote Parquet metadata…'):
            pf, read_lock = open_remote(path, token)
    else:
        local_mode = st.sidebar.radio('Local input', ['Upload files', 'Folder path'])
        if local_mode == 'Upload files':
            files = st.sidebar.file_uploader('Upload Parquet files', type=['parquet'], accept_multiple_files=True)
            if not files:
                st.info('Upload local Parquet files or choose Folder path.'); st.stop()
            uploaded = st.sidebar.selectbox('Parquet file', files, format_func=lambda item: item.name)
            path = f'upload:{uploaded.file_id}:{uploaded.name}'
            uploaded.seek(0)
            pf = pq.ParquetFile(uploaded)
        else:
            folder = Path(st.sidebar.text_input('Local dataset folder', str(folder))).expanduser()
            files = sorted(folder.rglob('*.parquet')) if folder.is_dir() else []
            if not files:
                st.info('Enter a local folder containing Parquet files.'); st.stop()
            path = st.sidebar.selectbox('Parquet file', files, format_func=lambda p: str(p.relative_to(folder)))
            pf = pq.ParquetFile(path)
except Exception as exc:
    st.error(f'Could not open dataset: {exc}')
    if remote:
        st.info('Check the link and access permissions. Gated datasets require accepting their terms on Hugging Face. '
                'Remote viewing requires huggingface_hub and fsspec[http].')
    st.stop()
names = pf.schema_arrow.names
if 'audio_group_cache' not in st.session_state:
    st.session_state.audio_group_cache = AudioGroupCache()
audio_cache = st.session_state.audio_group_cache

# Scope entries by source, credentials, and footer contents. Changing columns or
# page size preserves audio; replacing a local file or changing identity does not.
footer = pa.BufferOutputStream()
pf.metadata.write_metadata_file(footer)
source_version = sha256(footer.getvalue().to_pybytes()).hexdigest()
if remote:
    from huggingface_hub.utils import build_hf_headers
    identity = sha256(build_hf_headers(token=token or None).get('authorization', '').encode()).hexdigest()
elif isinstance(path, Path):
    stat = path.stat()
    identity = (stat.st_mtime_ns, stat.st_size)
else:
    identity = uploaded.file_id
audio_source = (str(path), source_version, identity)
st.sidebar.button('Clear cached audio', on_click=audio_cache.clear,
                  help='Release this session\'s decoded audio. Cached groups expire after 30 minutes; up to 256 MiB is retained.')

def guess(candidates):
    return next((n for c in candidates for n in names if n.lower() == c), None)

def mapping(label, default):
    options = [None] + names
    return st.sidebar.selectbox(label, options, index=options.index(default), format_func=lambda x: x or '(None)', key=f'{path}:{label}')

audio_guess = guess(['audio','speech','audio_bytes','wav','audio_path','file'])
if audio_guess is None:
    audio_guess = next((f.name for f in pf.schema_arrow if pa.types.is_struct(f.type) and 'bytes' in [s.name for s in f.type]), None)
audio = mapping('Audio column', audio_guess)
load_audio = True
if remote and audio:
    load_audio = st.sidebar.toggle('Load audio for this page', value=False, key=f'{path}:load_audio',
                                   help='Audio is embedded in large Parquet row groups. Enable to fetch audio after browsing the text.')
transcript = mapping('Transcription column', guess(['text','transcription','transcript','sentence','normalized_text','raw_text','caption']))
remaining = [n for n in names if n not in (audio, transcript)]
metadata = st.sidebar.multiselect('Visible metadata columns', remaining, default=remaining[:4], key=f'{path}:meta',
                                  help='Add or remove columns in the table. Audio and transcription are selected above.')
size = st.sidebar.selectbox('Rows per page', [5,10,20,50], index=1)
total = pf.metadata.num_rows
file_label = selected[0] if remote else uploaded.name if isinstance(path, str) else path.name
source_label = 'Hugging Face / Remote Parquet' if remote else 'Local Parquet'
st.html(f'<div class="pp-file"><span class="pp-source">{source_label}</span>'
        f'<span class="pp-filename">{escape(file_label)}</span></div>')
summary = st.columns(4)
summary[0].metric('Total rows (selected file)', f'{total:,}')
summary[1].metric('Columns', len(names))
language_metric = summary[2].empty()
language_metric.metric('Language (this page)', 'Loading...')
summary[3].metric('Mode', 'Remote' if remote else 'Local')
st.caption(f'{len(files):,} Parquet files available. Use the sidebar to choose a file and visible columns.')
with st.expander('Parquet schema'):
    st.code(str(pf.schema_arrow), language='text')
if not total: st.stop()
pages = (total + size - 1) // size
page_key = f'{path}:{size}:page'
if page_key not in st.session_state:
    st.session_state[page_key] = 1
st.session_state[page_key] = min(max(1, st.session_state[page_key]), pages)

def change_page(delta):
    st.session_state[page_key] = min(pages, max(1, st.session_state[page_key] + delta))

previous, jump, following = st.columns([1, 3, 1], vertical_alignment='bottom')
previous.button('Previous', on_click=change_page, args=(-1,), disabled=st.session_state[page_key] == 1,
                key=f'{page_key}:previous')
page = jump.number_input('Go to page', min_value=1, max_value=pages, step=1, key=page_key)
following.button('Next', on_click=change_page, args=(1,), disabled=st.session_state[page_key] == pages,
                 key=f'{page_key}:next')
start = (page-1)*size
end = min(start+size,total)
wanted = list(dict.fromkeys([n for n in [audio if load_audio else None,transcript,*metadata] if n is not None]))
if not wanted:
    st.warning('Select at least one column.'); st.stop()
rows = []
language_column = guess(['language', 'lang', 'language_name'])
read_columns = list(dict.fromkeys(wanted + ([language_column] if language_column else [])))
st.caption(f'Showing rows {start+1:,} to {end:,} of {total:,} | Page {page:,} of {pages:,}')
offset = 0
try:
    for i in range(pf.num_row_groups):
        count = pf.metadata.row_group(i).num_rows
        if offset+count > start and offset < end:
            audio_bytes = sum(pf.metadata.row_group(i).column(j).total_compressed_size
                              for j in range(pf.metadata.row_group(i).num_columns)
                              if audio and pf.metadata.row_group(i).column(j).path_in_schema.split('.')[0] == audio)
            other_columns = [name for name in read_columns if name != audio]
            with st.spinner('Loading transcripts and metadata...'), read_lock:
                table = pf.read_row_group(i, columns=other_columns)
            if audio and load_audio:
                cache_key = (audio_source, audio, i)
                audio_table = audio_cache.get(cache_key)
                if audio_table is None:
                    with st.spinner(f'Loading audio row group: {audio_bytes / 1024**2:.1f} MB...'), read_lock:
                        audio_table = pf.read_row_group(i, columns=[audio])
                    if not audio_cache.put(cache_key, audio_table):
                        st.caption('This audio group exceeds the 256 MiB cache limit; it will be fetched again if revisited.')
                # Join only the requested page below, avoiding Python copies of
                # all recordings in this group on each Streamlit rerun.
                table = table.append_column(audio, audio_table.column(audio))
            left, right = max(0,start-offset), min(count,end-offset)
            rows.extend(table.slice(left,right-left).to_pylist())
        offset += count
        if offset >= end: break
except Exception as exc:
    st.error(f'Could not read page: {exc}'); st.stop()
finally:
    if not remote:
        pf.close()

languages = sorted({str(row[language_column]) for row in rows
                    if language_column and row.get(language_column) is not None})
language_metric.metric('Language (this page)', ', '.join(languages) if languages else 'Unknown')

def play(col, value):
    hint = ''
    if isinstance(value, dict):
        hint = value.get('path') or ''
        value = value.get('bytes') or hint
    if isinstance(value, (bytes,bytearray,memoryview)):
        b = bytes(value)
        fmt = 'audio/wav' if b.startswith(b'RIFF') else 'audio/flac' if b.startswith(b'fLaC') else 'audio/ogg' if b.startswith(b'OggS') else 'audio/mpeg' if b.startswith(b'ID3') or str(hint).lower().endswith('.mp3') else 'audio/wav'
        col.audio(b, format=fmt)
    elif isinstance(value,str) and value:
        if value.startswith(('https://','http://')):
            col.audio(value); return
        p = Path(value)
        if remote:
            col.caption(f'Audio is stored as a separate file: {value}. Only embedded audio or HTTP audio links can be played remotely.')
            return
        candidates = [p, folder/p]
        if isinstance(path, Path): candidates.insert(1, path.parent/p)
        found = next((p for p in candidates if p.is_file()),None)
        if found: col.audio(str(found), format={'.mp3':'audio/mpeg','.flac':'audio/flac','.ogg':'audio/ogg','.m4a':'audio/mp4'}.get(found.suffix.lower(),'audio/wav'))
        else: col.caption(f'Audio file not found: {value}')
    else: col.caption('Unsupported or missing audio')

if remote and audio and not load_audio:
    st.info('Transcripts and metadata loaded. Enable “Load audio for this page” in the sidebar to fetch embedded audio. '
            'Parquet requires reading the audio row group, which may contain more recordings than this page.')
if transcript is None: st.warning('No transcription column selected.')
labels = ['Row'] + ([audio] if audio else []) + ([transcript] if transcript else []) + metadata
widths = [0.65] + ([3] if audio else []) + ([4] if transcript else []) + [1.5]*len(metadata)
for c,label in zip(st.columns(widths),labels): c.write(f'**{label}**')
st.divider()
for idx,row in enumerate(rows,start+1):
    cols = iter(st.columns(widths))
    next(cols).write(idx)
    if audio:
        c = next(cols)
        try:
            if load_audio: play(c,row.get(audio))
            else: c.caption('Enable Load audio in the sidebar')
        except Exception as exc: c.caption(f'Audio error: {exc}')
    if transcript: next(cols).write(row.get(transcript))
    for name in metadata:
        value = row.get(name)
        next(cols).write(f'<{len(value):,} bytes>' if isinstance(value,bytes) else str(value)[:1000])
    st.divider()
