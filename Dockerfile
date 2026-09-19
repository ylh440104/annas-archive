FROM node:22-slim AS assets

WORKDIR /app/assets

ARG UID=1000
ARG GID=1000

RUN apt-get update
RUN apt-get install -y build-essential
RUN rm -rf /var/lib/apt/lists/* /usr/share/doc /usr/share/man
RUN apt-get clean
RUN groupmod -g "${GID}" node && usermod -u "${UID}" -g "${GID}" node
RUN mkdir -p /node_modules && chown node:node -R /node_modules /app

USER node

COPY --chown=node:node assets/package.json assets/*yarn* ./

RUN yarn install
RUN yarn cache clean

ARG NODE_ENV="production"
ENV NODE_ENV="${NODE_ENV}" \
    PATH="${PATH}:/node_modules/.bin" \
    USER="node"

COPY --chown=node:node . ..

RUN if [ "${NODE_ENV}" != "development" ]; then \
    ../run yarn:build:js && ../run yarn:build:css; else mkdir -p /app/public; fi

CMD ["bash"]

###############################################################################

FROM --platform=linux/amd64 python:3.12-slim-trixie AS app

WORKDIR /app

RUN cat > /etc/apt/sources.list.d/debian.sources <<'EOF'
Types: deb
URIs: https://deb.debian.org/debian
Suites: trixie trixie-updates
Components: main contrib non-free non-free-firmware
Signed-By: /usr/share/keyrings/debian-archive-keyring.gpg

Types: deb
URIs: https://security.debian.org/debian-security
Suites: trixie-security
Components: main contrib non-free non-free-firmware
Signed-By: /usr/share/keyrings/debian-archive-keyring.gpg
EOF

RUN apt-get update
RUN apt-get install -y build-essential
RUN apt-get install -y curl
RUN apt-get install -y libpq-dev
RUN apt-get install -y python3-dev
RUN apt-get install -y default-libmysqlclient-dev
RUN apt-get install -y aria2
RUN apt-get install -y unrar
RUN apt-get install -y unzip
RUN apt-get install -y p7zip
RUN apt-get install -y curl
RUN apt-get install -y python3
RUN apt-get install -y python3-pip
RUN apt-get install -y ctorrent
RUN apt-get install -y mariadb-client
RUN apt-get install -y pv
RUN apt-get install -y rclone
RUN apt-get install -y gcc
RUN apt-get install -y g++
RUN apt-get install -y make
RUN apt-get install -y wget
RUN apt-get install -y git
RUN apt-get install -y cmake
RUN apt-get install -y ca-certificates
RUN apt-get install -y curl
RUN apt-get install -y gnupg
RUN apt-get install -y sshpass
RUN apt-get install -y p7zip-full
RUN apt-get install -y p7zip-rar
RUN apt-get install -y libatomic1
RUN apt-get install -y libglib2.0-0
RUN apt-get install -y pigz
RUN apt-get install -y parallel
RUN apt-get install -y shellcheck
RUN apt-get install -y jq
RUN apt-get install -y libpcre2-dev
RUN apt-get install -y imagemagick
RUN apt-get install -y retry

# https://github.com/nodesource/distributions
RUN mkdir -p /etc/apt/keyrings
RUN curl -fsSL https://deb.nodesource.com/gpgkey/nodesource-repo.gpg.key | gpg --dearmor -o /etc/apt/keyrings/nodesource.gpg
ENV NODE_MAJOR=20
RUN echo "deb [signed-by=/etc/apt/keyrings/nodesource.gpg] https://deb.nodesource.com/node_$NODE_MAJOR.x nodistro main" | tee /etc/apt/sources.list.d/nodesource.list
RUN apt-get update
RUN apt-get install nodejs -y
RUN npm install webtorrent-cli@4.1.0 -g
RUN webtorrent --version

# Install latest, with support for threading for t2sz
RUN git clone --depth 1 https://github.com/facebook/zstd --branch v1.5.6
RUN cd zstd && make
RUN cd zstd && make install
# Install t2sz
RUN git clone --depth 1 https://github.com/martinellimarco/t2sz --branch v1.1.2
RUN mkdir t2sz/build
RUN cd t2sz/build && cmake .. -DCMAKE_BUILD_TYPE="Release" 
RUN cd t2sz/build && make
RUN cd t2sz/build && make install
# Env for t2sz finding latest libzstd
ENV LD_LIBRARY_PATH=/usr/local/lib

RUN npm install elasticdump@6.112.0 -g

RUN wget https://github.com/mydumper/mydumper/releases/download/v0.20.1-1/mydumper_0.20.1-1.trixie_amd64.deb
RUN dpkg -i mydumper_*.deb

RUN rm -rf /var/lib/apt/lists/* /usr/share/doc /usr/share/man
RUN apt-get clean

COPY --from=ghcr.io/astral-sh/uv:0.11.2 /uv /bin/uv
ENV UV_PROJECT_ENVIRONMENT=/venv
ENV PATH="/venv/bin:/root/.local/bin:$PATH"

# Changing the default UV_LINK_MODE silences warnings about not being able to use hard links since the cache and sync target are on separate file systems.
ENV UV_LINK_MODE=copy
# Install dependencies
RUN --mount=type=cache,target=/root/.cache/uv \
    --mount=type=bind,source=uv.lock,target=uv.lock \
    --mount=type=bind,source=pyproject.toml,target=pyproject.toml \
    uv sync --frozen --no-install-project
# Install playwright's dependencies
RUN --mount=type=cache,target=/var/lib/apt/lists,sharing=locked \
    --mount=type=cache,target=/var/cache/apt,sharing=locked \
    --mount=type=tmpfs,target=/usr/share/doc \
    --mount=type=tmpfs,target=/usr/share/man \
    playwright install-deps chromium
RUN --mount=type=cache,target=/var/lib/apt/lists,sharing=locked \
    --mount=type=cache,target=/var/cache/apt,sharing=locked \
    --mount=type=tmpfs,target=/usr/share/doc \
    --mount=type=tmpfs,target=/usr/share/man \
    playwright install chromium --only-shell

# Download models
RUN echo 'import fast_langdetect; fast_langdetect.detect("dummy")' | python3
# RUN echo 'import sentence_transformers; sentence_transformers.SentenceTransformer("intfloat/multilingual-e5-small")' | python3

ARG FLASK_DEBUG="false"
ENV FLASK_DEBUG="${FLASK_DEBUG}" \
    FLASK_APP="allthethings.app" \
    FLASK_SKIP_DOTENV="true" \
    PYTHONUNBUFFERED="true" \
    PYTHONPATH="."

ENV PYTHONFAULTHANDLER=1

# Get pdf.js
RUN mkdir -p /public
RUN wget https://github.com/mozilla/pdf.js/releases/download/v4.5.136/pdfjs-4.5.136-dist.zip -O /public/pdfjs-4.5.136-dist.zip
RUN rm -rf /public/pdfjs
RUN mkdir /public/pdfjs
RUN unzip /public/pdfjs-4.5.136-dist.zip -d /public/pdfjs
# Remove lines
RUN sed -i -e '/if (fileOrigin !== viewerOrigin) {/,+2d' /public/pdfjs/web/viewer.mjs

# Get foliate.js
RUN git clone --depth 1 https://github.com/johnfactotum/foliate-js /public/foliatejs \
    && cd /public/foliatejs \
    && git fetch origin 34b9079a1b7a325febfb3728f632e636d402a372 --depth 1 \
    && git checkout 34b9079a1b7a325febfb3728f632e636d402a372 \
    && rm -rf /public/foliatejs/.git
# Monkey patch fetchFile (needed, as important metadata is lost when calling createObjectURL)
RUN sed -i 's/await fetchFile(file)/await window.parent.fetchFile(file)/g' /public/foliatejs/view.js
# Monkey patch onLoad to automatically refocus the iframe
RUN sed -i '/#onLoad({ detail: { doc } }) {/!b;n;a\\t\twindow.top.postMessage("refocus-iframe");' /public/foliatejs/reader.js
RUN sed -i 's/\.catch(e => console.error(e))//g' /public/foliatejs/reader.js

# Get djvu.js
RUN curl -L https://github.com/RussCoder/djvujs/releases/download/L.0.5.4_V.0.10.1/djvu.js --create-dirs -o /public/djvujs/djvu.js 
RUN curl -L https://github.com/RussCoder/djvujs/releases/download/L.0.5.4_V.0.10.1/djvu_viewer.js --create-dirs -o /public/djvujs/djvu_viewer.js 

# Get kthoom
RUN git clone --depth 1 https://github.com/codedread/kthoom /public/kthoom \
    && cd /public/kthoom \
    && git fetch origin 6ec1a413f26c42957c527879e75d03a705a3a8df --depth 1 \
    && git checkout 6ec1a413f26c42957c527879e75d03a705a3a8df \
    && rm -rf /public/kthoom/.git
# Monkey patch so that 404s are properly caught and propagated upwards 
RUN sed -i '/response = await fetch(this.#request);/a\
    if (!response.ok) throw new Error(`Fetch error: ${response.statusText}`);' /public/kthoom/code/book.js

# Get villain.js 
RUN curl -L https://raw.githubusercontent.com/btzr-io/Villain/8af69e32c3ba617e87dcd945126c2bef517302d5/packages/villain-react/dist/villain.js --create-dirs -o /public/villainjs/villain.js
RUN curl -L https://raw.githubusercontent.com/btzr-io/Villain/8af69e32c3ba617e87dcd945126c2bef517302d5/packages/villain-react/dist/style.css --create-dirs -o /public/villainjs/style.css
# Get libarchive.js (villain.js dependancy)
RUN wget https://github.com/nika-begiashvili/libarchivejs/archive/refs/tags/v1.3.0.zip -O /public/libarchive-v1.3.0.zip
RUN rm -rf /public/libarchivejs
RUN mkdir /public/libarchivejs
RUN unzip /public/libarchive-v1.3.0.zip -d /public/libarchivejs

# Get zip.js
# RUN curl -L https://raw.githubusercontent.com/gildas-lormeau/zip.js/refs/tags/v2.8.11/dist/zip.min.js --create-dirs -o /public/zipjs/zip.min.js
RUN wget https://github.com/gildas-lormeau/zip.js/archive/refs/tags/v2.7.57.zip -O /public/zipjs-v2.7.57.zip
RUN rm -rf /public/zipjs
RUN mkdir /public/zipjs
RUN unzip /public/zipjs-v2.7.57.zip -d /public/temp-zip 
RUN mv /public/temp-zip/zip.js-2.7.57/* /public/zipjs
RUN rm -rf /public/temp-zip

# Get easyqrcodejs
RUN curl -L https://unpkg.com/easyqrcodejs@4.6.2/dist/easy.qrcode.min.js --create-dirs -o /public/qrcode/easy.qrcode.min.js

COPY --from=assets /app/public /public

COPY . .

# Sync the project
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen

# RUN if [ "${FLASK_DEBUG}" != "true" ]; then \
#   ln -s /public /app/public && flask digest compile && rm -rf /app/public; fi

ENTRYPOINT ["/app/bin/docker-entrypoint-web"]

EXPOSE 8000

CMD ["gunicorn", "-c", "python:config.gunicorn", "allthethings.app:create_app()"]
