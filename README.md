# Universal ASR Dataset Viewer

[![Launch ParquetPeek](https://img.shields.io/badge/Launch%20App-ParquetPeek-FF4B4B?style=for-the-badge&logo=streamlit&logoColor=white)](https://parquetpeek.streamlit.app/)

> **Try it online: [parquetpeek.streamlit.app](https://parquetpeek.streamlit.app/)**  
> Open the viewer in your browser, upload a Parquet file or paste a Hugging Face
> link, and start exploring. No local installation required.

A Streamlit application for exploring automatic speech recognition (ASR)
datasets stored in Apache Parquet. Inspect transcripts, listen to recordings,
and choose the metadata columns you need from local files or Hugging Face links.

Remote browsing uses HTTP byte-range requests rather than saving the full
Parquet file to disk. Text and metadata load first; embedded audio is optional.

## Why this exists

This project started when I encountered Hugging Face's file-preview limitation
while trying to inspect Parquet files larger than 300 MB. I wanted to review
transcripts, listen to recordings, and inspect metadata without downloading
each large file in full just to see its contents.

Universal ASR Dataset Viewer provides a separate interface for that workflow:
paste a Hugging Face link, choose the columns you need, and browse the selected
file page by page. It reads remote Parquet metadata and the required column
chunks through HTTP byte-range requests, with optional audio loading and a
session-local audio cache. The same interface also supports local files and
general tabular datasets.

This motivation refers to the file-preview limit I encountered, rather than a
limit on what Hugging Face can store or what its separate Dataset Viewer can
display. Large audio row groups can still require substantial transfers when
audio is enabled.

## Features

- **Two data sources:** upload local Parquet files, browse a local folder, or
  paste a Hugging Face dataset, folder, or file link.
- **Configurable table:** select audio and transcription columns, then add or
  remove visible metadata columns.
- **Audio playback:** play embedded audio bytes, HTTP audio URLs, and available
  local audio files. Starting a recording automatically pauses the others.
- **Audio cache:** reuse loaded row groups across pages and column changes,
  with a separate memory cache for each browser session.
- **Pagination:** Previous/Next controls, direct page selection, and 5, 10, 20,
  or 50 rows per page.
- **Dataset overview:** selected-file row count, schema column count, page
  language, viewing mode, and expandable Parquet schema.
- **Authenticated access:** optional Hugging Face token or saved local login.

## Requirements

- Python **3.11** is the verified development version.
- `pip` and a virtual environment.
- Git to clone the repository, or download and extract its ZIP archive.
- Internet access for package installation and Hugging Face browsing.

Application dependencies are listed in [requirements.txt](requirements.txt):

| Package | Purpose |
| --- | --- |
| `streamlit` | Web interface and audio players |
| `pyarrow` | Parquet metadata, schemas, and row-group reads |
| `huggingface_hub` | Repository file discovery, file URLs, and authentication |
| `fsspec[http]` | Remote file access through HTTP byte ranges; includes `aiohttp` |

The dependency file pins the direct packages to the development environment.
It is not a complete lockfile of all transitive dependencies.

## Installation

Clone your fork or this repository. Replace `<repository-url>` with its GitHub
clone URL; it is a placeholder, not a literal command argument.

```bash
git clone <repository-url> universal-asr-viewer
cd universal-asr-viewer
```

### Windows PowerShell

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m streamlit run Universal_ASR_Viewer.py
```

If PowerShell blocks activation, you can run the environment's Python directly:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m streamlit run Universal_ASR_Viewer.py
```

### macOS / Linux

```bash
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m streamlit run Universal_ASR_Viewer.py
```

Open the local URL printed by Streamlit, usually `http://localhost:8501`.
Press `Ctrl+C` in the terminal to stop the server.

## Usage

### Local files

1. Select **Local files** in the sidebar.
2. Choose **Upload files** and select one or more `.parquet` files, or choose
   **Folder path** and enter a folder containing Parquet files. Folder discovery
   includes subfolders.
3. Select a Parquet file.
4. Choose the **Audio column**, **Transcription column**, and **Visible metadata
   columns**. Select `(None)` to hide audio or transcription.
5. Set the page size and browse using the main page controls.

The default folder is `data/` beside the application; creating it is optional.
Datasets are not bundled with the application.

### Hugging Face links

1. Select **Hugging Face link**.
2. Paste an HTTPS dataset repository, folder, or Parquet file link.
3. Select a discovered Parquet file if the link points to a repository or folder.
4. Choose the visible columns and browse the table.
5. Enable **Load audio for this page** to fetch and play embedded recordings.

Supported link shapes (`owner`, `dataset`, and file paths are examples):

```text
https://huggingface.co/datasets/owner/dataset
https://huggingface.co/datasets/owner/dataset/tree/main/data
https://huggingface.co/datasets/owner/dataset/blob/main/data/part-00000.parquet
https://huggingface.co/datasets/owner/dataset/resolve/main/data/part-00000.parquet
```

Branch names other than `main` are supported. A repository link uses `main`;
use a folder or file link to select a different revision. Arbitrary web hosts,
bare repository IDs, and datasets without Parquet files are not supported.

### Private or gated datasets

Public, unrestricted datasets generally do not require a token. For restricted
datasets, enter an authorized token in the password field or log in on the
machine running the app:

```bash
hf auth login
```

For gated datasets, first accept the dataset's terms and obtain access on
Hugging Face. A browser sign-in alone does not authenticate the Python app.

**Accessing gated repositories in the deployed app:**

1. Confirm your Hugging Face account has approved access to the dataset.
2. Create a **read-access token** at [Hugging Face token settings](https://huggingface.co/settings/tokens).
   If using a fine-grained token, grant access to the gated dataset.
3. In the deployed app, paste your token into **Hugging Face token (optional)**.
4. Paste the dataset link again to load the file with your credentials.

Each visitor should use their own approved account's token. The deployed server
does not inherit your browser sign-in or a login saved on your local computer.
Keep tokens out of source files and Git commits.

## Dataset compatibility

The viewer can browse **most datasets stored as Parquet**, including datasets
without audio. For a non-audio dataset, set **Audio column** to `(None)`,
optionally set **Transcription column** to `(None)`, and choose the fields to
display under **Visible metadata columns**.

Compatibility depends on the source and the data representation:

| Area | Support and limitations |
| --- | --- |
| Sources | Local uploads, local folders, and Hugging Face dataset links. Arbitrary remote hosts are not supported. |
| Tabular data | Text, numbers, and other metadata can be displayed. Nested fields receive a basic text representation; long metadata values are truncated in the table. |
| Audio | Embedded audio bytes, accessible HTTP(S) audio URLs, and local audio paths. Arrays of audio samples are not supported. |
| Multiple files | Browse one Parquet file at a time. Row counts and pagination cover the selected file. |
| Restricted datasets | Private or gated Hugging Face datasets require appropriate authorization. |
| Other media | Images and videos do not have specialized previews. |

Parquet is a flexible format, so the viewer does not guarantee specialized
handling for every possible schema or encoding.

## Supported data and audio

Column names are detected automatically when possible and can be overridden in
the sidebar. Typical transcript names include `text`, `transcript`,
`transcription`, and `sentence`.

Audio can be stored as:

- Binary audio bytes.
- A Hugging Face-style struct: `audio: struct<bytes: binary, path: string>`.
- An HTTP(S) audio URL.
- A local file path accessible to the app process.

For folder-based input, local audio paths are checked as provided, relative to
the selected Parquet file, and relative to the chosen dataset folder. Uploaded
Parquet files do not include companion audio files. Remote relative audio paths
are not resolved; use embedded bytes or directly accessible HTTP audio URLs.
Playback depends on the encoding and the browser's audio support. Audio arrays
with a sampling rate are not currently supported as an input representation.

## Performance and scope

The viewer reads selected columns from the row groups overlapping the current
page. Parquet row groups may contain more records than the displayed page.
For embedded audio, even a small page can require tens of megabytes of transfer.
The loading indicator reports each audio row group's compressed size.

Remote audio is disabled initially so transcripts and metadata appear first.
Remote file handles and repository listings are cached for five minutes, and
HTTP reads use in-memory read-ahead. Decoded audio row groups are not persistently
saved to disk. A session-local cache retains up to **256 MiB** of decoded audio
columns for **30 minutes** from loading. Pages sharing a row group and changes
to visible metadata reuse cached audio. Least recently used groups are evicted
when the cache is full; a group larger than the limit is played without being
cached. Use **Clear cached audio** in the sidebar to release cached groups.
Reloading into a new session, expiration, or eviction requires loading audio
again. First-time loading still needs the complete selected audio row group.

Row counts and pagination apply to the **selected Parquet file**, not all shards
in the repository. The language summary reflects the **current page**, and shows
`Unknown` when no recognized language column is available. This is a dataset
browser; it does not transcribe audio or calculate WER/CER.

## Deploy with Streamlit Community Cloud

1. Publish the files listed below to a GitHub repository.
2. Sign in to [Streamlit Community Cloud](https://share.streamlit.io/).
3. Create an app, select the repository and branch, and set the entrypoint to
   `Universal_ASR_Viewer.py`.
4. Select Python 3.11 in deployment settings and deploy. Dependencies are
   installed from `requirements.txt`.

On a hosted app, folder paths refer to the **server's filesystem**. Visitors
should use uploads or Hugging Face links. Uploads and tokens entered in the app
are processed by that server. Use a trusted deployment for restricted data.
Private HTTP audio URLs must also be accessible to the browser's player.

Large audio transfers and simultaneous users can exceed a hosting provider's
memory or network limits. Keep page sizes modest and audio loading optional.

## Troubleshooting

| Problem | What to check |
| --- | --- |
| `ModuleNotFoundError` | Activate the environment and run `python -m pip install -r requirements.txt`. Start Streamlit with the same Python interpreter. |
| Link format error | Paste an `https://huggingface.co/datasets/...` URL, without surrounding Markdown or other text. |
| No Parquet files found | Check the folder and branch; the dataset may use another storage format. |
| Access denied / 401 / 403 | Confirm the token's permissions and dataset access; accept any gated dataset terms. |
| Rows appear but audio does not | Enable **Load audio for this page** and verify the selected audio column. |
| Audio takes a long time | Wait for the reported audio row-group transfer. Fewer displayed rows may still share the same group. |
| Local audio file not found | Check the path on the machine running the app; an upload does not bring its companion files. |
| Missing or incorrect columns | Override the automatically detected columns in the sidebar. |
| Large file upload rejected | Use Folder path locally or a Hugging Face link; upload limits are controlled by Streamlit's `server.maxUploadSize` setting. |

## Repository layout

```text
.
|-- Universal_ASR_Viewer.py
|-- requirements.txt
|-- README.md
|-- LICENSE
`-- .gitignore
```

The `.gitignore` uses an allowlist so datasets, virtual environments, notebooks,
credentials, and unrelated scripts stay local. Add an explicit exception when
introducing a new project file. Ignore rules do not remove files already tracked
by Git.

## Contributing

Issues and pull requests are welcome. Describe the problem, steps to reproduce,
Python/package versions, and expected behavior. Share public sample links or a
small synthetic Parquet file rather than private recordings or access tokens.

Before submitting a change, verify local browsing, column selection, pagination,
and any affected remote/audio behavior. Keep dependencies in `requirements.txt`
and update this README when user-facing behavior changes.

## License

Released under the [MIT License](LICENSE). Dataset content is not included and
remains subject to its respective license and access terms.
