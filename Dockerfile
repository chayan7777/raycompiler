# Backend-only FastAPI + multi-language compilers & preloaded libraries runtime
FROM python:3.13-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    EXECUTION_MODE=hybrid \
    NLTK_DATA=/usr/local/share/nltk_data \
    PATH="/usr/local/go/bin:${PATH}"

WORKDIR /app

COPY --from=golang:1.23-bookworm /usr/local/go /usr/local/go
COPY --from=composer:2 /usr/bin/composer /usr/local/bin/composer

# Install C, C++, Java, Go, Rust, Ruby, PHP, and Node.js 22 (JS/TS + web modules)
RUN apt-get update && apt-get install -y --no-install-recommends \
      bash \
      ca-certificates \
      curl \
      default-jdk-headless \
      g++ \
      gcc \
      gnupg \
      libcurl4-openssl-dev \
      libsqlite3-dev \
      libssl-dev \
      make \
      php-cli \
      php-curl \
      php-mbstring \
      php-xml \
      php-zip \
      pkg-config \
      ruby-dev \
      ruby-full \
      ruby-nokogiri \
      rustc \
      unzip \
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
      aiohttp pyarrow python-docx pypdf textblob \
    && pip install --no-cache-dir --prefer-binary \
      --extra-index-url https://download.pytorch.org/whl/cpu \
      torch \
    && mkdir -p /usr/local/share/nltk_data \
    && python -m nltk.downloader -d /usr/local/share/nltk_data \
      punkt punkt_tab vader_lexicon stopwords wordnet omw-1.4 \
      averaged_perceptron_tagger averaged_perceptron_tagger_eng words names

# Pre-load curated Node JS/TS + HTML web libraries/modules into backend/.user_libs/node
RUN mkdir -p /app/backend/.user_libs/node /app/backend/.user_libs/ruby \
    && printf '{"name":"ray-user-libs","private":true}\n' > /app/backend/.user_libs/node/package.json \
    && npm install --prefix /app/backend/.user_libs/node --no-audit --no-fund \
      lodash axios express cheerio mathjs decimal.js dayjs luxon date-fns \
      zod validator rxjs uuid nanoid yaml marked crypto-js chalk ramda \
      tsx typescript \
      tailwindcss bootstrap bulma animate.css @picocss/pico \
      chart.js d3 three p5 leaflet echarts gsap lucide sweetalert2 \
      swiper aos sortablejs canvas-confetti alpinejs htmx.org \
      vue react react-dom preact lit dompurify highlight.js

# Pre-load curated Ruby gems into backend/.user_libs/ruby (system ruby-nokogiri already provides nokogiri fallback)
RUN GEM_HOME=/app/backend/.user_libs/ruby GEM_PATH=/app/backend/.user_libs/ruby \
      gem install --no-document --install-dir /app/backend/.user_libs/ruby httparty \
    && (GEM_HOME=/app/backend/.user_libs/ruby GEM_PATH=/app/backend/.user_libs/ruby \
      gem install --no-document --install-dir /app/backend/.user_libs/ruby nokogiri || true)

COPY backend/ ./backend/

# Pre-load curated Java (Maven JARs), C++ & C (headers), Go (modules + GOCACHE), and PHP (Composer) libraries
RUN cd /app/backend && python -c "import asyncio; from app.packages import install_all_packages; res=[(l, *asyncio.run(install_all_packages(l))) for l in ('java','cpp','c','go','php')]; print(res); assert all(ok for _, ok, _ in res), res" \
    && cd /app/backend && python -c "from app.packages import ensure_cpp_bits_header; ensure_cpp_bits_header()" \
    && (g++ -std=c++20 -O0 -pthread -x c++-header /app/backend/.user_libs/cpp/bits/stdc++.h -o /app/backend/.user_libs/cpp/bits/stdc++.h.gch || true) \
    && (g++ -std=c++20 -O0 -pthread -x c++-header /app/backend/.user_libs/cpp/nlohmann/json.hpp -o /app/backend/.user_libs/cpp/nlohmann/json.hpp.gch || true) \
    && (cd /app/backend/.user_libs/go/workspace \
    && printf 'package main\nimport ("fmt"; "github.com/google/uuid")\nfunc main(){ fmt.Println(len(uuid.NewString())) }\n' > _warm_check.go \
    && GOCACHE=/app/backend/.user_libs/go/cache GOPATH=/app/backend/.user_libs/go GOMODCACHE=/app/backend/.user_libs/go/pkg/mod GOTOOLCHAIN=local CGO_ENABLED=0 \
      go build -ldflags="-s -w" -o /tmp/_warm_check _warm_check.go \
    && /tmp/_warm_check && rm -f _warm_check.go /tmp/_warm_check || true)

EXPOSE 8000

CMD ["sh", "-c", "uvicorn app.main:app --app-dir backend --host 0.0.0.0 --port ${PORT:-8000} --timeout-keep-alive 75"]
