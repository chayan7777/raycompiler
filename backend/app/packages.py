"""Library catalog, missing-library detection, and on-demand package installer."""

import asyncio
from dataclasses import dataclass
import importlib.metadata
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from typing import Optional

import httpx

from .config import BASE_DIR, Settings, settings

USER_LIBS_DIR = BASE_DIR / ".user_libs"
PYTHON_LIBS_DIR = USER_LIBS_DIR / "python"
NODE_LIBS_DIR = USER_LIBS_DIR / "node"
RUBY_LIBS_DIR = USER_LIBS_DIR / "ruby"
GO_LIBS_DIR = USER_LIBS_DIR / "go"
RUNTIMES_DIR = USER_LIBS_DIR / "runtimes"
CPP_INCLUDE_DIR = USER_LIBS_DIR / "cpp"
MPL_CONFIG_DIR = USER_LIBS_DIR / "mplconfig"

PACKAGE_NAME_RE = re.compile(r"^[A-Za-z0-9@][A-Za-z0-9._/@=\[\]<>!~,+-]{0,127}$")
SINGLE_SPEC_RE = re.compile(r"^[A-Za-z0-9@][A-Za-z0-9._/@=\[\]<>!~,+-]{0,99}$")

PYTHON_IMPORT_TO_PYPI: dict[str, str] = {
    "bs4": "beautifulsoup4",
    "cv2": "opencv-python-headless",
    "PIL": "pillow",
    "sklearn": "scikit-learn",
    "skimage": "scikit-image",
    "yaml": "pyyaml",
    "dotenv": "python-dotenv",
    "dateutil": "python-dateutil",
    "Crypto": "pycryptodome",
    "Cryptodome": "pycryptodomex",
    "jwt": "PyJWT",
    "nx": "networkx",
    "np": "numpy",
    "pd": "pandas",
    "plt": "matplotlib",
    "sns": "seaborn",
    "pylab": "matplotlib",
    "mpl_toolkits": "matplotlib",
    "fitz": "PyMuPDF",
    "docx": "python-docx",
    "pptx": "python-pptx",
    "Bio": "biopython",
    "telegram": "python-telegram-bot",
    "discord": "discord.py",
    "git": "GitPython",
    "serial": "pyserial",
    "usb": "pyusb",
    "websocket": "websocket-client",
    "dns": "dnspython",
    "attr": "attrs",
    "nacl": "PyNaCl",
    "magic": "python-magic",
    "nmap": "python-nmap",
    "Levenshtein": "python-Levenshtein",
    "googleapiclient": "google-api-python-client",
    "google.generativeai": "google-generativeai",
    "google.genai": "google-genai",
    "speech_recognition": "SpeechRecognition",
    "psycopg2": "psycopg2-binary",
    "mysql": "mysql-connector-python",
    "tf": "tensorflow",
    "youtube_dl": "youtube-dl",
    "yt_dlp": "yt-dlp",
    "pytube": "pytubefix",
    "openai": "openai",
    "anthropic": "anthropic",
    "plotly": "plotly",
    "bokeh": "bokeh",
    "altair": "altair",
    "statsmodels": "statsmodels",
    "xgboost": "xgboost",
    "lightgbm": "lightgbm",
    "polars": "polars",
    "duckdb": "duckdb",
    "pyarrow": "pyarrow",
    "tabulate": "tabulate",
    "tqdm": "tqdm",
    "colorama": "colorama",
    "faker": "faker",
    "pytest": "pytest",
    "httpx": "httpx",
    "aiohttp": "aiohttp",
    "openpyxl": "openpyxl",
    "pydantic": "pydantic",
    "fastapi": "fastapi",
    "flask": "flask",
    "uvicorn": "uvicorn",
    "lxml": "lxml",
    "markdown": "markdown",
    "jinja2": "Jinja2",
    "toml": "toml",
    "nltk": "nltk",
    "textblob": "textblob",
    "wordcloud": "wordcloud",
    "mpmath": "mpmath",
    "cryptography": "cryptography",
    "sqlalchemy": "SQLAlchemy",
    "click": "click",
    "typer": "typer",
    "loguru": "loguru",
    "regex": "regex",
    "jsonschema": "jsonschema",
    "pypdf": "pypdf",
    "pypdf2": "PyPDF2",
    "qrcode": "qrcode",
    "psutil": "psutil",
    "imageio": "imageio",
    "pytz": "pytz",
    # Python 3.13 removed stdlib compatibility backports (PEP 594)
    "audioop": "audioop-lts",
    "aifc": "standard-aifc",
    "chunk": "standard-chunk",
    "cgi": "legacy-cgi",
    "cgitb": "legacy-cgi",
    "crypt": "legacycrypt",
    "imghdr": "standard-imghdr",
    "nntplib": "standard-nntplib",
    "pipes": "standard-pipes",
    "sndhdr": "standard-sndhdr",
    "sunau": "standard-sunau",
    "telnetlib": "telnetlib3",
    "uu": "standard-uu",
    "xdrlib": "standard-xdrlib",
}

PYTHON_WHEEL_FALLBACKS: dict[str, str] = {
    "pygame": "pygame-ce",
    "pytube": "pytubefix",
    "psycopg2": "psycopg2-binary",
    "pil": "pillow",
    "cv2": "opencv-python-headless",
}


def _canonical_pkg_name(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name.strip()).lower()


def _parse_requested_packages(raw: str) -> list[str]:
    """Normalize user input like 'pip install numpy pandas', 'import cv2', quotes, or comma lists."""
    text = raw.strip().strip("\"'`")
    if not text:
        return []
    text = re.sub(
        r"^(?:python3?\s+-m\s+pip\s+install|pip3?\s+install|npm\s+i(?:nstall)?|gem\s+install)\s+",
        "",
        text,
        flags=re.IGNORECASE,
    ).strip()
    m_from = re.match(r"^from\s+([A-Za-z0-9_.]+)\s+import\b", text)
    if m_from:
        text = m_from.group(1)
    else:
        m_imp = re.match(r"^import\s+([A-Za-z0-9_.,\s]+?)(?:\s+as\s+[A-Za-z0-9_]+)?$", text)
        if m_imp:
            text = m_imp.group(1)

    tokens = [
        tok.strip().strip("\"'`")
        for tok in re.split(r"[\s,]+", text)
        if tok.strip() and not tok.strip().startswith("-")
    ]
    return [tok for tok in tokens if SINGLE_SPEC_RE.match(tok)]


@dataclass(frozen=True)
class LibraryEntry:
    """Catalog entry describing a library/package for a language."""

    name: str
    package: str
    category: str
    description: str
    builtin: bool = False


LIBRARY_CATALOG: dict[str, list[LibraryEntry]] = {
    "python": [
        LibraryEntry("math / random / statistics", "math", "Standard Library", "Built-in numeric, trig, and statistics modules", builtin=True),
        LibraryEntry("collections / itertools / heapq", "collections", "Standard Library", "Data structures, combinatorics, and priority queues", builtin=True),
        LibraryEntry("json / re / datetime / pathlib", "json", "Standard Library", "Parsing, regex, dates, and filesystem paths", builtin=True),
        LibraryEntry("numpy", "numpy", "Data & Math", "Fast N-dimensional arrays and linear algebra"),
        LibraryEntry("pandas", "pandas", "Data & Math", "DataFrames, CSV/JSON analysis, and tabular pipelines"),
        LibraryEntry("scipy", "scipy", "Data & Math", "Scientific computing, optimization, and signal processing"),
        LibraryEntry("sympy", "sympy", "Data & Math", "Symbolic mathematics, calculus, and algebra solver"),
        LibraryEntry("scikit-learn", "scikit-learn", "AI & Machine Learning", "Classification, regression, clustering, and preprocessing"),
        LibraryEntry("matplotlib", "matplotlib", "Visualization", "2D plotting, charts, and scientific figures"),
        LibraryEntry("seaborn", "seaborn", "Visualization", "Statistical data visualization built on matplotlib"),
        LibraryEntry("torch", "torch", "AI & Machine Learning", "PyTorch tensors and deep neural networks"),
        LibraryEntry("requests", "requests", "Web & APIs", "Human-friendly HTTP client library"),
        LibraryEntry("beautifulsoup4", "beautifulsoup4", "Web & APIs", "HTML & XML parsing and web scraping"),
        LibraryEntry("networkx", "networkx", "Graphs & Algorithms", "Graph theory, shortest paths, and network analysis"),
        LibraryEntry("pillow", "pillow", "Imaging", "Image processing and manipulation (PIL)"),
        LibraryEntry("rich", "rich", "CLI & Utilities", "Rich terminal formatting, tables, and progress bars"),
        LibraryEntry("pyyaml", "pyyaml", "Data Formats", "YAML parser and emitter"),
        LibraryEntry("plotly", "plotly", "Visualization", "Interactive charting and scientific visualization"),
        LibraryEntry("tabulate", "tabulate", "CLI & Utilities", "Pretty-print tabular data in terminal"),
        LibraryEntry("tqdm", "tqdm", "CLI & Utilities", "Fast extensible progress bars"),
        LibraryEntry("colorama", "colorama", "CLI & Utilities", "Cross-platform colored terminal text"),
        LibraryEntry("faker", "faker", "Testing & Data", "Generate synthetic names, addresses, and test datasets"),
        LibraryEntry("pytest", "pytest", "Testing & Data", "Python testing framework"),
        LibraryEntry("httpx", "httpx", "Web & APIs", "Async and sync HTTP client for Python"),
        LibraryEntry("openpyxl", "openpyxl", "Data Formats", "Read and write Excel (.xlsx) workbooks"),
        LibraryEntry("opencv-python-headless", "opencv-python-headless", "Computer Vision", "OpenCV image and vision algorithms (cv2)"),
        LibraryEntry("statsmodels", "statsmodels", "Data & Math", "Statistical modeling, regressions, and time-series"),
        LibraryEntry("nltk", "nltk", "NLP & Text", "Natural Language Toolkit for tokenization and NLP"),
        LibraryEntry("wordcloud", "wordcloud", "Visualization", "Generate word cloud graphics cleanly"),
        LibraryEntry("fastapi", "fastapi", "Web & APIs", "Modern Python web framework & API router"),
        LibraryEntry("flask", "flask", "Web & APIs", "Lightweight WSGI web framework"),
        LibraryEntry("sqlalchemy", "sqlalchemy", "Database", "SQL toolkit and Object-Relational Mapper"),
        LibraryEntry("cryptography", "cryptography", "Security", "Symmetric/asymmetric encryption and primitives"),
        LibraryEntry("pydantic", "pydantic", "Data Formats", "Runtime data validation using Python type hints"),
    ],
    "javascript": [
        LibraryEntry("fs / path / crypto / http", "node:fs", "Node Built-in", "Core Node.js filesystem, crypto, and HTTP APIs", builtin=True),
        LibraryEntry("lodash", "lodash", "Utilities", "Functional array, object, and collection helpers"),
        LibraryEntry("axios", "axios", "Web & APIs", "Promise-based HTTP client"),
        LibraryEntry("express", "express", "Web & APIs", "Minimal and flexible Node.js web framework"),
        LibraryEntry("cheerio", "cheerio", "Web & APIs", "Fast HTML/XML parser with jQuery-like selectors"),
        LibraryEntry("mathjs", "mathjs", "Data & Math", "Extensive math, matrices, and unit evaluation"),
        LibraryEntry("decimal.js", "decimal.js", "Data & Math", "Arbitrary-precision decimal arithmetic"),
        LibraryEntry("dayjs", "dayjs", "Date & Time", "Lightweight immutable date parsing & formatting"),
        LibraryEntry("luxon", "luxon", "Date & Time", "Modern immutable date, time, and timezone API"),
        LibraryEntry("date-fns", "date-fns", "Date & Time", "Modular functional date utility library"),
        LibraryEntry("zod", "zod", "Validation", "Schema declaration and runtime validation"),
        LibraryEntry("validator", "validator", "Validation", "String validators and sanitizers"),
        LibraryEntry("rxjs", "rxjs", "Reactive", "Reactive extensions for async event streams"),
        LibraryEntry("uuid", "uuid", "Utilities", "RFC-compliant UUID generation"),
        LibraryEntry("nanoid", "nanoid", "Utilities", "Compact URL-safe unique string ID generator"),
        LibraryEntry("yaml", "yaml", "Data Formats", "Complete YAML 1.2 parser and serializer"),
        LibraryEntry("marked", "marked", "Data Formats", "Fast Markdown parser and HTML compiler"),
        LibraryEntry("crypto-js", "crypto-js", "Security", "JavaScript cryptographic hashes and ciphers"),
        LibraryEntry("chalk", "chalk", "CLI & Utilities", "Terminal string styling"),
        LibraryEntry("ramda", "ramda", "Utilities", "Practical functional programming library"),
    ],
    "typescript": [
        LibraryEntry("node:fs / node:crypto / node:path", "node:fs", "Node Built-in", "Core Node.js runtime APIs", builtin=True),
        LibraryEntry("zod", "zod", "Validation", "TypeScript-first schema validation with type inference"),
        LibraryEntry("lodash", "lodash", "Utilities", "Collection, object, and functional utilities"),
        LibraryEntry("axios", "axios", "Web & APIs", "Typed HTTP client for APIs"),
        LibraryEntry("express", "express", "Web & APIs", "Web framework & middleware router"),
        LibraryEntry("mathjs", "mathjs", "Data & Math", "Matrices, complex numbers, and symbolic expressions"),
        LibraryEntry("decimal.js", "decimal.js", "Data & Math", "Arbitrary-precision decimal math"),
        LibraryEntry("dayjs", "dayjs", "Date & Time", "Modern date manipulation"),
        LibraryEntry("luxon", "luxon", "Date & Time", "Immutable timezone-aware DateTime API"),
        LibraryEntry("rxjs", "rxjs", "Reactive", "Typed reactive streams and operators"),
        LibraryEntry("yaml", "yaml", "Data Formats", "Typed YAML parser and stringifier"),
        LibraryEntry("uuid", "uuid", "Utilities", "UUID v4/v7 generators"),
    ],
    "cpp": [
        LibraryEntry("<bits/stdc++.h>", "bits/stdc++.h", "Competitive STL", "All-in-one C++ standard library header", builtin=True),
        LibraryEntry("<iostream> / <iomanip>", "iostream", "Standard C++", "Console input/output and stream formatting", builtin=True),
        LibraryEntry("<vector> / <map> / <set> / <unordered_map>", "vector", "STL Containers", "Dynamic arrays, trees, and hash tables", builtin=True),
        LibraryEntry("<algorithm> / <numeric>", "algorithm", "STL Algorithms", "Sorting, binary search, accumulate, permutations", builtin=True),
        LibraryEntry("<cmath> / <complex>", "cmath", "Math", "Math functions and complex arithmetic", builtin=True),
        LibraryEntry("<thread> / <mutex> / <future>", "thread", "Concurrency", "C++17 multithreading primitives", builtin=True),
    ],
    "c": [
        LibraryEntry("<stdio.h> / <stdlib.h>", "stdio.h", "Standard C", "Standard I/O, memory allocation, conversions", builtin=True),
        LibraryEntry("<string.h> / <ctype.h>", "string.h", "Strings", "String manipulation and character checks", builtin=True),
        LibraryEntry("<math.h>", "math.h", "Math", "Trigonometry, powers, logarithms (-lm linked)", builtin=True),
        LibraryEntry("<stdint.h> / <stdbool.h>", "stdint.h", "Types", "Fixed-width integers and boolean types", builtin=True),
        LibraryEntry("<time.h> / <limits.h>", "time.h", "Utilities", "Time utilities and numeric limits", builtin=True),
    ],
    "java": [
        LibraryEntry("java.util.* (ArrayList, HashMap, Scanner)", "java.util", "Java Core", "Collections, streams, and Scanner I/O", builtin=True),
        LibraryEntry("java.math.* (BigInteger, BigDecimal)", "java.math", "Math", "Arbitrary-precision arithmetic", builtin=True),
        LibraryEntry("java.time.* (LocalDate, Duration)", "java.time", "Date & Time", "Modern ISO date and time API", builtin=True),
        LibraryEntry("java.io.* / java.nio.*", "java.io", "I/O", "Streams, readers, and NIO buffers", builtin=True),
    ],
    "bash": [
        LibraryEntry("awk / sed / grep / jq", "coreutils", "Shell Tools", "Unix text processing & stream utilities", builtin=True),
        LibraryEntry("curl / sort / uniq / xargs", "shell", "CLI Tools", "Networking, sorting, and command pipelines", builtin=True),
    ],
    "go": [
        LibraryEntry("fmt / strings / sort / math", "fmt", "Go Stdlib", "Core formatting, sorting, and math packages", builtin=True),
        LibraryEntry("encoding/json / net/http", "encoding/json", "Web & Data", "Built-in JSON encoding and HTTP server/client", builtin=True),
        LibraryEntry("sync / time / crypto", "sync", "Concurrency", "Goroutine synchronization and crypto", builtin=True),
    ],
    "rust": [
        LibraryEntry("std::collections (Vec, HashMap, BTreeMap)", "std::collections", "Rust Stdlib", "Zero-cost standard collections", builtin=True),
        LibraryEntry("std::io / std::fs / std::sync", "std::io", "System & Concurrency", "I/O traits and thread safety", builtin=True),
    ],
    "ruby": [
        LibraryEntry("json / net/http / securerandom", "json", "Ruby Stdlib", "Built-in JSON, HTTP, and crypto utilities", builtin=True),
        LibraryEntry("httparty", "httparty", "Web & APIs", "Clean HTTP client gem"),
        LibraryEntry("nokogiri", "nokogiri", "Web & Parsing", "HTML/XML parser gem"),
    ],
    "php": [
        LibraryEntry("SPL / JSON / PDO / DateTime", "spl", "PHP Core", "Standard PHP Library, JSON, and DateTime", builtin=True),
    ],
    "html": [
        # Built-in Web Platform Standards & Browser Modules
        LibraryEntry("HTML5 & Semantic Tags", "html5", "Web Markup", "header, main, section, dialog, details, video, audio, svg", builtin=True),
        LibraryEntry("CSS3 Flexbox, Grid & Variables", "css3", "Styling", "display: flex/grid, @keyframes, custom properties, container queries", builtin=True),
        LibraryEntry("DOM & Events API", "dom", "Browser Core", "document.querySelector, addEventListener, MutationObserver, CustomEvent", builtin=True),
        LibraryEntry("ES Modules & Import Maps", "es-modules", "Modules", "<script type=\"module\">, import/export, importmap, dynamic import()", builtin=True),
        LibraryEntry("Canvas 2D & WebGL2", "canvas-webgl", "Graphics API", "HTMLCanvasElement, 2D drawing context, WebGL shaders, requestAnimationFrame", builtin=True),
        LibraryEntry("SVG Vector Graphics", "svg", "Graphics API", "Inline <svg>, <path>, gradients, filters, procedural vector DOM", builtin=True),
        LibraryEntry("Fetch, Streams & JSON", "fetch-api", "Networking API", "fetch(), Request/Response, AbortController, ReadableStream", builtin=True),
        LibraryEntry("Web Storage & IndexedDB", "web-storage", "Storage API", "localStorage, sessionStorage, IndexedDB, Cache API", builtin=True),
        LibraryEntry("Web Audio API", "web-audio", "Media API", "AudioContext, oscillators, gain/filter nodes, AnalyserNode", builtin=True),
        LibraryEntry("Web Components & Shadow DOM", "web-components", "Modules", "customElements.define, attachShadow, <template>, <slot>", builtin=True),
        LibraryEntry("Web Workers & Channels", "web-workers", "Concurrency API", "Worker, SharedWorker, postMessage, BroadcastChannel", builtin=True),
        LibraryEntry("Intersection, Resize & Clipboard", "web-observers", "Browser APIs", "IntersectionObserver, ResizeObserver, navigator.clipboard, Fullscreen", builtin=True),
        # CSS Frameworks & UI Kits
        LibraryEntry("Tailwind CSS", "tailwindcss", "CSS Framework", "Utility-first CSS classes and responsive design system"),
        LibraryEntry("Bootstrap", "bootstrap", "CSS Framework", "Responsive grid, UI components, modals, and JS bundle"),
        LibraryEntry("Bulma", "bulma", "CSS Framework", "Modern Flexbox CSS framework with clean components"),
        LibraryEntry("Animate.css", "animate.css", "CSS Animations", "Drop-in cross-browser CSS3 keyframe animations"),
        LibraryEntry("Pico CSS", "@picocss/pico", "CSS Framework", "Minimal, classless semantic HTML5 CSS framework"),
        # Charts, Data Visualization, Maps & 3D
        LibraryEntry("Chart.js", "chart.js", "Charts & DataViz", "Responsive HTML5 Canvas charts (bar, line, pie, radar, doughnut)"),
        LibraryEntry("D3.js", "d3", "Charts & DataViz", "Data-driven SVG, Canvas, scales, transitions, and layouts"),
        LibraryEntry("Three.js", "three", "3D & WebGL", "3D WebGL scenes, cameras, geometries, lighting, and shaders"),
        LibraryEntry("p5.js", "p5", "Creative Coding", "Creative coding canvas sketches, generative art, and interaction"),
        LibraryEntry("Leaflet", "leaflet", "Maps & GIS", "Lightweight interactive maps with markers, layers, and GeoJSON"),
        LibraryEntry("Apache ECharts", "echarts", "Charts & DataViz", "Rich interactive charts, dashboards, and gauge visualizations"),
        # Animation, Icons & Interactive UI Modules
        LibraryEntry("GSAP", "gsap", "Animation", "High-performance JavaScript timeline and scroll animations"),
        LibraryEntry("Lucide Icons", "lucide", "Icons", "Clean crisp SVG icon pack with instant DOM hydration"),
        LibraryEntry("SweetAlert2", "sweetalert2", "UI Widgets", "Customizable, accessible modal dialogs, alerts, and prompts"),
        LibraryEntry("Swiper", "swiper", "UI Widgets", "Modern touch slider, gallery, and carousel module"),
        LibraryEntry("AOS", "aos", "Animation", "Animate On Scroll reveal triggers using HTML data attributes"),
        LibraryEntry("SortableJS", "sortablejs", "UI Widgets", "Lightweight drag-and-drop reorderable lists and grids"),
        LibraryEntry("Canvas Confetti", "canvas-confetti", "Animation", "Performant celebratory confetti particles on HTML5 Canvas"),
        # Reactive Frameworks & HTML Modules
        LibraryEntry("Alpine.js", "alpinejs", "Frontend Framework", "Lightweight declarative HTML reactivity via x-data and x-on"),
        LibraryEntry("htmx", "htmx.org", "HTML Modules", "AJAX requests, CSS transitions, and WebSockets directly in HTML attributes"),
        LibraryEntry("Vue.js", "vue", "Frontend Framework", "Progressive reactive UI framework (ESM & global builds)"),
        LibraryEntry("React", "react", "Frontend Framework", "Declarative component-based UI library"),
        LibraryEntry("ReactDOM", "react-dom", "Frontend Framework", "DOM renderer and root mounting for React components"),
        LibraryEntry("Preact", "preact", "Frontend Framework", "Fast 3kB React-compatible library ideal for native HTML ES modules"),
        LibraryEntry("Lit", "lit", "Web Components", "Simple fast Web Components library built on native custom elements"),
        # Markdown, Sanitizers, Code Highlighting & JS Modules
        LibraryEntry("Marked", "marked", "Markdown & Text", "Fast Markdown parser and HTML compiler for static/dynamic pages"),
        LibraryEntry("DOMPurify", "dompurify", "Security", "Fast XSS sanitizer for untrusted HTML, MathML, and SVG"),
        LibraryEntry("Highlight.js", "highlight.js", "Code Highlighting", "Automatic syntax highlighting for HTML <pre><code> blocks"),
        LibraryEntry("Axios", "axios", "HTTP Module", "Promise-based HTTP client for browser API requests"),
        LibraryEntry("Day.js", "dayjs", "Utilities", "Lightweight 2kB date/time parsing, formatting, and manipulation"),
        LibraryEntry("Lodash", "lodash", "Utilities", "Modular JavaScript utility functions for arrays, objects, and strings"),
    ],
}

HTML_BUILTIN_MODULES: set[str] = {
    entry.package.lower() for entry in LIBRARY_CATALOG["html"] if entry.builtin
} | {
    "html",
    "css",
    "js",
    "javascript",
    "canvas",
    "webgl",
    "web-apis",
    "localstorage",
    "indexeddb",
}

HTML_CDN_SNIPPETS: dict[str, str] = {
    "tailwindcss": '<script src="https://cdn.tailwindcss.com"></script>',
    "bootstrap": '<link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/bootstrap@5/dist/css/bootstrap.min.css">\n<script src="https://cdn.jsdelivr.net/npm/bootstrap@5/dist/js/bootstrap.bundle.min.js"></script>',
    "bulma": '<link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/bulma/css/bulma.min.css">',
    "animate.css": '<link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/animate.css/animate.min.css">',
    "@picocss/pico": '<link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/@picocss/pico/css/pico.min.css">',
    "chart.js": '<script src="https://cdn.jsdelivr.net/npm/chart.js"></script>',
    "d3": '<script src="https://cdn.jsdelivr.net/npm/d3@7"></script>',
    "three": '<script type="module">\n  import * as THREE from "https://esm.sh/three";\n</script>',
    "p5": '<script src="https://cdn.jsdelivr.net/npm/p5/lib/p5.min.js"></script>',
    "leaflet": '<link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/leaflet/dist/leaflet.css">\n<script src="https://cdn.jsdelivr.net/npm/leaflet/dist/leaflet.js"></script>',
    "echarts": '<script src="https://cdn.jsdelivr.net/npm/echarts/dist/echarts.min.js"></script>',
    "gsap": '<script src="https://cdn.jsdelivr.net/npm/gsap/dist/gsap.min.js"></script>',
    "lucide": '<script src="https://unpkg.com/lucide@latest"></script>',
    "sweetalert2": '<script src="https://cdn.jsdelivr.net/npm/sweetalert2@11"></script>',
    "swiper": '<link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/swiper@11/swiper-bundle.min.css">\n<script src="https://cdn.jsdelivr.net/npm/swiper@11/swiper-bundle.min.js"></script>',
    "aos": '<link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/aos/dist/aos.css">\n<script src="https://cdn.jsdelivr.net/npm/aos/dist/aos.js"></script>',
    "sortablejs": '<script src="https://cdn.jsdelivr.net/npm/sortablejs/Sortable.min.js"></script>',
    "canvas-confetti": '<script src="https://cdn.jsdelivr.net/npm/canvas-confetti/dist/confetti.browser.min.js"></script>',
    "alpinejs": '<script defer src="https://cdn.jsdelivr.net/npm/alpinejs@3/dist/cdn.min.js"></script>',
    "htmx.org": '<script src="https://cdn.jsdelivr.net/npm/htmx.org/dist/htmx.min.js"></script>',
    "vue": '<script src="https://cdn.jsdelivr.net/npm/vue@3/dist/vue.global.prod.js"></script>',
    "react": '<script crossorigin src="https://cdn.jsdelivr.net/npm/react@18/umd/react.production.min.js"></script>',
    "react-dom": '<script crossorigin src="https://cdn.jsdelivr.net/npm/react-dom@18/umd/react-dom.production.min.js"></script>',
    "preact": '<script type="module">\n  import { h, render } from "https://esm.sh/preact";\n</script>',
    "lit": '<script type="module">\n  import { html, css, LitElement } from "https://esm.sh/lit";\n</script>',
    "marked": '<script src="https://cdn.jsdelivr.net/npm/marked/marked.min.js"></script>',
    "dompurify": '<script src="https://cdn.jsdelivr.net/npm/dompurify/dist/purify.min.js"></script>',
    "highlight.js": '<link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/highlight.js/styles/github-dark.min.css">\n<script src="https://cdn.jsdelivr.net/npm/@highlightjs/cdn-assets/highlight.min.js"></script>',
    "axios": '<script src="https://cdn.jsdelivr.net/npm/axios/dist/axios.min.js"></script>',
    "dayjs": '<script src="https://cdn.jsdelivr.net/npm/dayjs/dayjs.min.js"></script>',
    "lodash": '<script src="https://cdn.jsdelivr.net/npm/lodash/lodash.min.js"></script>',
}


def _find_local_web_assets(pkg_name: str) -> tuple[Optional[str], Optional[str], bool]:
    """Return (css_rel_path, js_rel_path, is_esm) inside NODE_LIBS_DIR/node_modules/<pkg> if present."""
    pkg_dir = NODE_LIBS_DIR / "node_modules" / pkg_name
    if not pkg_dir.exists() or not pkg_dir.is_dir():
        return None, None, False

    css_candidates: list[str] = []
    js_candidates: list[str] = []
    is_esm = False

    pkg_json_path = pkg_dir / "package.json"
    meta: dict = {}
    if pkg_json_path.exists():
        try:
            meta = json.loads(pkg_json_path.read_text(encoding="utf-8"))
        except Exception:
            meta = {}

    for key in ("style",):
        val = meta.get(key)
        if isinstance(val, str) and val.endswith(".css"):
            css_candidates.append(val.lstrip("./"))
    for key in ("unpkg", "jsdelivr", "browser", "module", "main"):
        val = meta.get(key)
        if isinstance(val, str):
            clean = val.lstrip("./")
            if clean.endswith(".css"):
                css_candidates.append(clean)
            elif clean.endswith((".js", ".mjs", ".cjs")):
                js_candidates.append(clean)
                if key == "module" or clean.endswith(".mjs"):
                    is_esm = True

    dist_dir = pkg_dir / "dist"
    if dist_dir.is_dir():
        for pattern in ("*.min.css", "*.css"):
            for match in sorted(dist_dir.rglob(pattern)):
                css_candidates.append(match.relative_to(pkg_dir).as_posix())
        for pattern in ("*.umd.min.js", "*.umd.js", "*.global.prod.js", "*.min.js", "*.js", "*.mjs"):
            for match in sorted(dist_dir.rglob(pattern)):
                rel = match.relative_to(pkg_dir).as_posix()
                js_candidates.append(rel)

    css_rel = next((c for c in css_candidates if (pkg_dir / c).is_file()), None)
    js_rel = next((c for c in js_candidates if (pkg_dir / c).is_file()), None)
    if js_rel and js_rel.endswith(".mjs"):
        is_esm = True
    return css_rel, js_rel, is_esm


def get_html_package_snippet(pkg_name: str, installed: bool) -> Optional[str]:
    """Return an HTML <link>/<script> snippet for a web library or module."""
    if installed:
        css_rel, js_rel, is_esm = _find_local_web_assets(pkg_name)
        tags: list[str] = []
        if css_rel:
            tags.append(f'<link rel="stylesheet" href="/api/html/vendor/{pkg_name}/{css_rel}">')
        if js_rel:
            if is_esm:
                tags.append(f'<script type="module">\n  import * as lib from "/api/html/vendor/{pkg_name}/{js_rel}";\n</script>')
            else:
                tags.append(f'<script src="/api/html/vendor/{pkg_name}/{js_rel}"></script>')
        if tags:
            return "\n".join(tags)

    if pkg_name in HTML_CDN_SNIPPETS:
        return HTML_CDN_SNIPPETS[pkg_name]
    return f'<script src="https://cdn.jsdelivr.net/npm/{pkg_name}"></script>'


def resolve_html_vendor_file(asset_path: str) -> Optional[Path]:
    """Resolve an asset path safely inside NODE_LIBS_DIR/node_modules."""
    nm_root = (NODE_LIBS_DIR / "node_modules").resolve()
    if not nm_root.exists():
        return None
    clean = asset_path.lstrip("/")
    if not clean:
        return None
    target = (nm_root / clean).resolve()
    try:
        target.relative_to(nm_root)
    except ValueError:
        return None
    if target.is_file():
        return target
    return None


def ensure_cpp_bits_header() -> Path:
    """Create a portable C++20 <bits/stdc++.h> header for C++ if missing."""
    bits_dir = CPP_INCLUDE_DIR / "bits"
    header = bits_dir / "stdc++.h"
    content = (
        "#pragma once\n"
        "#include <algorithm>\n"
        "#include <array>\n"
        "#include <bitset>\n"
        "#include <cassert>\n"
        "#include <cctype>\n"
        "#include <chrono>\n"
        "#include <climits>\n"
        "#include <cmath>\n"
        "#include <complex>\n"
        "#include <cstdio>\n"
        "#include <cstdlib>\n"
        "#include <cstring>\n"
        "#include <deque>\n"
        "#include <functional>\n"
        "#include <future>\n"
        "#include <iomanip>\n"
        "#include <iostream>\n"
        "#include <iterator>\n"
        "#include <limits>\n"
        "#include <list>\n"
        "#include <map>\n"
        "#include <memory>\n"
        "#include <mutex>\n"
        "#include <numeric>\n"
        "#include <optional>\n"
        "#include <queue>\n"
        "#include <random>\n"
        "#include <ranges>\n"
        "#include <set>\n"
        "#include <span>\n"
        "#include <sstream>\n"
        "#include <stack>\n"
        "#include <string>\n"
        "#include <string_view>\n"
        "#include <thread>\n"
        "#include <tuple>\n"
        "#include <unordered_map>\n"
        "#include <unordered_set>\n"
        "#include <utility>\n"
        "#include <variant>\n"
        "#include <vector>\n"
    )
    if not header.exists() or "#include <ranges>" not in header.read_text(encoding="utf-8"):
        bits_dir.mkdir(parents=True, exist_ok=True)
        header.write_text(content, encoding="utf-8")
    return CPP_INCLUDE_DIR


def _installed_python_packages() -> set[str]:
    """Return canonical lowercase names of installed Python packages."""
    names: set[str] = set()
    search_paths = [str(PYTHON_LIBS_DIR)] if PYTHON_LIBS_DIR.exists() else []
    search_paths.extend(sys.path)
    for dist in importlib.metadata.distributions(path=search_paths):
        pkg_name = dist.metadata.get("Name")
        if pkg_name:
            names.add(_canonical_pkg_name(pkg_name))
    return names


def _installed_node_packages() -> set[str]:
    """Return installed npm package names inside USER_LIBS_DIR/node/node_modules."""
    nm = NODE_LIBS_DIR / "node_modules"
    if not nm.exists():
        return set()
    installed: set[str] = set()
    for child in nm.iterdir():
        if child.name.startswith("."):
            continue
        if child.name.startswith("@") and child.is_dir():
            for scoped in child.iterdir():
                installed.add(f"{child.name}/{scoped.name}")
        else:
            installed.add(child.name)
    return installed


def _installed_ruby_packages() -> set[str]:
    """Return installed Ruby gem names inside RUBY_LIBS_DIR/specifications."""
    specs_dir = RUBY_LIBS_DIR / "specifications"
    if not specs_dir.exists():
        return set()
    installed: set[str] = set()
    for spec_file in specs_dir.glob("*.gemspec"):
        # Gemspecs look like 'httparty-0.21.0.gemspec'
        base = spec_file.stem
        gem_name = re.sub(r"-[0-9].*$", "", base)
        if gem_name:
            installed.add(gem_name.lower())
    return installed


def list_packages(language: str) -> dict:
    """Return catalog entries + any extra user-installed packages for a language."""
    entries = LIBRARY_CATALOG.get(language, [])
    installed_python = _installed_python_packages() if language == "python" else set()
    installed_node = _installed_node_packages() if language in {"javascript", "typescript", "html"} else set()
    installed_ruby = _installed_ruby_packages() if language == "ruby" else set()

    items: list[dict] = []
    seen_packages: set[str] = set()

    for entry in entries:
        norm = _canonical_pkg_name(entry.package)
        if entry.builtin:
            is_installed = True
        elif language == "python":
            is_installed = norm in installed_python
        elif language in {"javascript", "typescript", "html"}:
            is_installed = entry.package in installed_node
        elif language == "ruby":
            is_installed = entry.package.lower() in installed_ruby
        else:
            is_installed = entry.builtin

        seen_packages.add(norm if language == "python" else entry.package)
        item = {
            "name": entry.name,
            "package": entry.package,
            "category": entry.category,
            "description": entry.description,
            "builtin": entry.builtin,
            "installed": is_installed,
        }
        if language == "html" and not entry.builtin:
            item["snippet"] = get_html_package_snippet(entry.package, is_installed)
        items.append(item)

    if language == "python" and PYTHON_LIBS_DIR.exists():
        for dist in importlib.metadata.distributions(path=[str(PYTHON_LIBS_DIR)]):
            pkg_name = dist.metadata.get("Name")
            if not pkg_name:
                continue
            norm = _canonical_pkg_name(pkg_name)
            if norm not in seen_packages:
                seen_packages.add(norm)
                items.append(
                    {
                        "name": pkg_name,
                        "package": pkg_name,
                        "category": "Installed Library",
                        "description": dist.metadata.get("Summary") or "Loaded Python package",
                        "builtin": False,
                        "installed": True,
                    }
                )
    elif language in {"javascript", "typescript", "html"}:
        for pkg_name in sorted(installed_node):
            if pkg_name not in seen_packages:
                seen_packages.add(pkg_name)
                extra_item = {
                    "name": pkg_name,
                    "package": pkg_name,
                    "category": "Installed Web Module" if language == "html" else "Installed Library",
                    "description": "Loaded browser/npm module" if language == "html" else "Loaded npm package",
                    "builtin": False,
                    "installed": True,
                }
                if language == "html":
                    extra_item["snippet"] = get_html_package_snippet(pkg_name, True)
                items.append(extra_item)
    elif language == "ruby":
        for pkg_name in sorted(installed_ruby):
            if pkg_name not in seen_packages:
                seen_packages.add(pkg_name)
                items.append(
                    {
                        "name": pkg_name,
                        "package": pkg_name,
                        "category": "Installed Library",
                        "description": "Loaded Ruby gem",
                        "builtin": False,
                        "installed": True,
                    }
                )

    supports_install = language in {"python", "javascript", "typescript", "ruby", "html"}
    return {
        "language": language,
        "supports_install": supports_install,
        "packages": items,
    }


def detect_missing_library(
    language: str,
    stderr: str,
    compile_output: str,
) -> tuple[Optional[str], Optional[str]]:
    """Detect missing module/package from execution errors.

    Returns (display_module_name, installable_package_name) or (None, None).
    """
    combined = "\n".join(part for part in [stderr, compile_output] if part)
    if not combined:
        return None, None

    if language == "python":
        m = re.search(r"(?:ModuleNotFoundError|ImportError):\s+No module named ['\"]([^'\"]+)['\"]", combined)
        if m:
            full_mod = m.group(1).strip()
            mod = full_mod.split(".")[0].strip()
            pkg = PYTHON_IMPORT_TO_PYPI.get(
                full_mod,
                PYTHON_IMPORT_TO_PYPI.get(
                    mod,
                    PYTHON_IMPORT_TO_PYPI.get(mod.lower(), mod),
                ),
            )
            if SINGLE_SPEC_RE.match(pkg):
                return mod, pkg

    if language in {"javascript", "typescript"}:
        m = re.search(
            r"(?:Cannot find module|Cannot find package)\s+['\"]([^'\"]+)['\"]",
            combined,
        )
        if not m:
            m = re.search(r"ERR_MODULE_NOT_FOUND[^\n]*?['\"]([^'\"]+)['\"]", combined)
        if m:
            mod = m.group(1).strip()
            if not mod.startswith(".") and not mod.startswith("/") and not mod.startswith("node:"):
                pkg = "/".join(mod.split("/")[:2]) if mod.startswith("@") else mod.split("/")[0]
                if SINGLE_SPEC_RE.match(pkg):
                    return mod, pkg

    if language == "ruby":
        m = re.search(r"cannot load such file --\s+([^\s(]+)", combined)
        if m:
            pkg = m.group(1).split("/")[0].strip()
            if SINGLE_SPEC_RE.match(pkg):
                return pkg, pkg

    return None, None


def _summarize_installer_error(raw_output: str, pkg_label: str) -> str:
    text = raw_output.strip()
    if not text:
        return f"Failed to install '{pkg_label}'."
    err_lines = [
        line.strip()
        for line in text.splitlines()
        if line.strip().startswith(("ERROR:", "npm error", "FATAL:", "E: "))
    ]
    summary = err_lines[-1] if err_lines else text.splitlines()[-1].strip()
    if "No matching distribution found" in text or "Requires-Python" in text:
        py_ver = f"{sys.version_info.major}.{sys.version_info.minor}"
        return (
            f"No compatible package release found on PyPI for '{pkg_label}' on Python {py_ver}. "
            f"({summary})"
        )
    return summary[:320]


def _resolve_python_targets(tokens: list[str]) -> tuple[list[str], list[str]]:
    """Separate built-in stdlib modules from external PyPI packages."""
    builtins_found: list[str] = []
    pypi_targets: list[str] = []
    stdlib_names = getattr(sys, "stdlib_module_names", frozenset())

    for tok in tokens:
        base = re.split(r"[<>=!~;\[]", tok, maxsplit=1)[0].strip()
        # Only check exact stdlib match if NOT mapped to a backport (e.g. audioop -> audioop-lts)
        mapped = PYTHON_IMPORT_TO_PYPI.get(
            tok,
            PYTHON_IMPORT_TO_PYPI.get(
                base,
                PYTHON_IMPORT_TO_PYPI.get(base.lower()),
            ),
        )
        if mapped:
            pypi_targets.append(tok.replace(base, mapped, 1) if tok != base else mapped)
        elif base in stdlib_names and importlib.util.find_spec(base) is not None:
            builtins_found.append(base)
        else:
            pypi_targets.append(tok)
    return builtins_found, pypi_targets


def install_package_local(language: str, package: str) -> tuple[bool, str]:
    """Install one or more third-party libraries into Ray Compiler's isolated user library folder."""
    tokens = _parse_requested_packages(package)
    if not tokens:
        return False, f"Invalid library name: {package}"

    from .languages import get_augmented_path

    exec_path = get_augmented_path()
    env = os.environ.copy()
    env["PATH"] = exec_path

    if language == "python":
        builtins_found, pypi_targets = _resolve_python_targets(tokens)
        if not pypi_targets:
            joined = ", ".join(builtins_found)
            return True, f"'{joined}' is already built into Python."

        PYTHON_LIBS_DIR.mkdir(parents=True, exist_ok=True)
        base_cmd = [
            sys.executable,
            "-m",
            "pip",
            "install",
            "--disable-pip-version-check",
            "--no-input",
            "--no-warn-script-location",
            "--upgrade",
            "--prefer-binary",
            "--target",
            str(PYTHON_LIBS_DIR),
        ]
        try:
            proc = subprocess.run(
                [*base_cmd, *pypi_targets],
                env=env,
                capture_output=True,
                text=True,
                timeout=240,
            )
        except subprocess.TimeoutExpired:
            return False, f"Timed out while downloading '{', '.join(pypi_targets)}'."

        if proc.returncode != 0:
            # Retry with known prebuilt drop-in binary wheel alternatives (e.g. pygame -> pygame-ce)
            fallback_targets = [
                PYTHON_WHEEL_FALLBACKS.get(t.lower(), t) for t in pypi_targets
            ]
            if fallback_targets != pypi_targets:
                try:
                    retry_proc = subprocess.run(
                        [*base_cmd, *fallback_targets],
                        env=env,
                        capture_output=True,
                        text=True,
                        timeout=240,
                    )
                    if retry_proc.returncode == 0:
                        loaded = ", ".join(fallback_targets)
                        return True, f"Loaded '{loaded}' successfully."
                except subprocess.TimeoutExpired:
                    pass
            return False, _summarize_installer_error(
                f"{proc.stderr}\n{proc.stdout}", ", ".join(pypi_targets)
            )

        loaded_parts = pypi_targets + ([f"{b} (built-in)" for b in builtins_found] if builtins_found else [])
        return True, f"Loaded '{', '.join(loaded_parts)}' successfully."

    if language in {"javascript", "typescript", "html"}:
        html_builtins: list[str] = []
        npm_targets = tokens
        if language == "html":
            html_builtins = [tok for tok in tokens if tok.lower() in HTML_BUILTIN_MODULES]
            npm_targets = [tok for tok in tokens if tok.lower() not in HTML_BUILTIN_MODULES]
            if not npm_targets:
                joined = ", ".join(html_builtins)
                return True, f"'{joined}' is already built into HTML5 & modern browsers."

        npm_bin = shutil.which("npm", path=exec_path)
        if not npm_bin:
            return False, "npm is not installed on this runtime."
        NODE_LIBS_DIR.mkdir(parents=True, exist_ok=True)
        pkg_json = NODE_LIBS_DIR / "package.json"
        if not pkg_json.exists():
            pkg_json.write_text('{"name":"ray-user-libs","private":true}\n', encoding="utf-8")
        cmd = [
            npm_bin,
            "install",
            "--prefix",
            str(NODE_LIBS_DIR),
            "--no-audit",
            "--no-fund",
            *npm_targets,
        ]
        try:
            proc = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=180)
        except subprocess.TimeoutExpired:
            return False, f"Timed out while downloading '{', '.join(npm_targets)}'."
        if proc.returncode != 0:
            return False, _summarize_installer_error(f"{proc.stderr}\n{proc.stdout}", ", ".join(npm_targets))
        loaded_parts = npm_targets + ([f"{b} (built-in)" for b in html_builtins] if html_builtins else [])
        return True, f"Loaded '{', '.join(loaded_parts)}' successfully."

    if language == "ruby":
        gem_bin = shutil.which("gem", path=exec_path)
        if not gem_bin:
            return False, "RubyGems (gem) is not installed on this runtime."
        RUBY_LIBS_DIR.mkdir(parents=True, exist_ok=True)
        env["GEM_HOME"] = str(RUBY_LIBS_DIR)
        env["GEM_PATH"] = str(RUBY_LIBS_DIR)
        cmd = [
            gem_bin,
            "install",
            "--no-document",
            "--conservative",
            "--install-dir",
            str(RUBY_LIBS_DIR),
            *tokens,
        ]
        try:
            proc = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=180)
        except subprocess.TimeoutExpired:
            return (
                False,
                f"Timed out while downloading Ruby gem '{', '.join(tokens)}'. "
                "The host Ruby runtime may require a newer Ruby (3.x+) via Homebrew.",
            )
        if proc.returncode != 0:
            return False, _summarize_installer_error(f"{proc.stderr}\n{proc.stdout}", ", ".join(tokens))
        return True, f"Loaded '{', '.join(tokens)}' successfully."

    return False, f"On-demand package downloads are not supported for {language}."


async def install_package(
    language: str,
    package: str,
    cfg: Settings = settings,
) -> tuple[bool, str]:
    """Install a library on Colab bridge if configured, else locally."""
    tokens = _parse_requested_packages(package)
    if not tokens:
        return False, f"Invalid library name: {package}"
    clean_pkg = " ".join(tokens) if len(tokens) > 1 else tokens[0]

    if cfg.execution_mode in {"colab", "hybrid"} and cfg.colab_bridge_url:
        headers = {"Content-Type": "application/json"}
        if cfg.colab_bridge_secret:
            headers["Authorization"] = f"Bearer {cfg.colab_bridge_secret}"
        try:
            async with httpx.AsyncClient(timeout=125.0) as client:
                resp = await client.post(
                    f"{cfg.colab_bridge_url}/packages/install",
                    json={"language": language, "package": clean_pkg},
                    headers=headers,
                )
            if resp.status_code == 200:
                body = resp.json()
                return bool(body.get("installed")), str(body.get("message", ""))
            if cfg.execution_mode == "colab":
                return False, "Package installer service is unavailable."
        except (httpx.HTTPError, ValueError):
            if cfg.execution_mode == "colab":
                return False, "Package installer service is unavailable."

    return await asyncio.to_thread(install_package_local, language, clean_pkg)


async def install_all_packages(
    language: str,
    cfg: Settings = settings,
) -> tuple[bool, str]:
    """Install all unloaded catalog libraries/modules for a supported language."""
    current = list_packages(language)
    if not current.get("supports_install"):
        return False, f"On-demand package downloads are not supported for {language}."

    missing = [
        item["package"]
        for item in current.get("packages", [])
        if not item.get("builtin") and not item.get("installed")
    ]
    if not missing:
        return True, f"All {language} catalog libraries are already loaded."

    if language in {"javascript", "typescript", "html", "ruby", "python"}:
        # Install in batches of 15 so long pip/npm lists resolve cleanly
        batch_size = 15
        failed: list[str] = []
        for idx in range(0, len(missing), batch_size):
            batch = missing[idx : idx + batch_size]
            ok, msg = await install_package(language, " ".join(batch), cfg)
            if not ok:
                # Fallback individually inside failed batch so one bad pkg doesn't block others
                for single in batch:
                    s_ok, _s_msg = await install_package(language, single, cfg)
                    if not s_ok:
                        failed.append(single)
        if failed and len(failed) == len(missing):
            return False, msg
        loaded_count = len(missing) - len(failed)
        if failed:
            return True, (
                f"Loaded {loaded_count} {language} libraries "
                f"({len(failed)} skipped: {', '.join(failed[:5])})."
            )
        return True, f"Loaded all {loaded_count} {language} libraries and modules successfully."

    return False, f"Bulk package installation is not supported for {language}."
