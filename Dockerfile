# Backend-only FastAPI + multi-language compilers & preloaded libraries runtime
FROM python:3.13-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    EXECUTION_MODE=hybrid \
    NLTK_DATA=/usr/local/share/nltk_data

WORKDIR /app

# Install C, C++, Java, Go, Rust, Ruby, PHP, and Node.js 22 (JS/TS + web modules)
RUN apt-get update && apt-get install -y --no-install-recommends \
      bash \
      ca-certificates \
      curl \
      default-jdk-headless \
      g++ \
      gcc \
      gnupg \
      golang-go \
      make \
      php-cli \
      pkg-config \
      ruby-dev \
      ruby-full \
      ruby-nokogiri \
      rustc \
      zlib1g-dev \
    && curl -fsSL https://deb.nodesource.com/setup_22.x | bash - \
    && apt-get install -y --no-install-recommends nodejs \
    && rm -rf /var/lib/apt/lists/*

COPY backend/requirements.txt ./backend/requirements.txt
RUN pip install --no-cache-dir --prefer-binary -r backend/requirements.txt

# Pre-load curated Python libraries (data, ML, math, visualization, web, security, NLP)
RUN pip install --no-cache-dir --prefer-binary \
      numpy pandas scipy sympy scikit-learn matplotlib seaborn \
      requests beautifulsoup4 networkx pillow rich pyyaml plotly \
      tabulate tqdm colorama faker pytest openpyxl opencv-python-headless \
      statsmodels nltk wordcloud flask sqlalchemy cryptography polars duckdb \
      pycryptodome PyJWT PyMuPDF qrcode lxml markdown Jinja2 mpmath \
    && pip install --no-cache-dir --prefer-binary \
      --extra-index-url https://download.pytorch.org/whl/cpu \
      torch \
    && mkdir -p /usr/local/share/nltk_data \
    && python -m nltk.downloader -d /usr/local/share/nltk_data punkt punkt_tab

COPY backend/ ./backend/

# Pre-load curated Node JS/TS + HTML web libraries/modules into backend/.user_libs/node
RUN mkdir -p /app/backend/.user_libs/node /app/backend/.user_libs/ruby \
    && printf '{"name":"ray-user-libs","private":true}\n' > /app/backend/.user_libs/node/package.json \
    && npm install --prefix /app/backend/.user_libs/node --no-audit --no-fund \
      lodash axios express cheerio mathjs decimal.js dayjs luxon date-fns \
      zod validator rxjs uuid nanoid yaml marked crypto-js chalk ramda \
      tailwindcss bootstrap bulma animate.css @picocss/pico \
      chart.js d3 three p5 leaflet echarts gsap lucide sweetalert2 \
      swiper aos sortablejs canvas-confetti alpinejs htmx.org \
      vue react react-dom preact lit dompurify highlight.js

# Pre-load curated Ruby gems into backend/.user_libs/ruby (system ruby-nokogiri already provides nokogiri fallback)
RUN GEM_HOME=/app/backend/.user_libs/ruby GEM_PATH=/app/backend/.user_libs/ruby \
      gem install --no-document --install-dir /app/backend/.user_libs/ruby httparty \
    && (GEM_HOME=/app/backend/.user_libs/ruby GEM_PATH=/app/backend/.user_libs/ruby \
      gem install --no-document --install-dir /app/backend/.user_libs/ruby nokogiri || true)

EXPOSE 8000

CMD ["sh", "-c", "uvicorn app.main:app --app-dir backend --host 0.0.0.0 --port ${PORT:-8000} --timeout-keep-alive 75"]
