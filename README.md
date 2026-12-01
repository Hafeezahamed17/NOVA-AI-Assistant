# NOVA

NOVA is a beginner-friendly personal AI assistant built with Python, Google's
official Gemini SDK, Streamlit, and SQLite. It answers questions, remembers
conversations across app restarts, and can choose to use a safe built-in
calculator or web search tool.

## Run locally

1. Install Python 3.10 or later.
2. Create and activate a virtual environment:

   ```powershell
   py -m venv .venv
   .venv\Scripts\Activate.ps1
   ```

3. Install dependencies:

   ```powershell
   python -m pip install -r requirements.txt
   ```

4. Copy `.env.example` to `.env` and set `GEMINI_API_KEY` to your Gemini API key.
   `GEMINI_MODEL` defaults to `gemini-3.5-flash-lite`.
5. Start NOVA:

   ```powershell
   streamlit run app.py
   ```

Keep `.env` private. It is excluded from Git by `.gitignore`.

The SQLite database is created automatically at `nova.sqlite3` in the project
folder. Set `NOVA_DATABASE_PATH` in `.env` to choose another location.

## Chat interface

NOVA's chat workspace has light and dark themes, searchable conversation history
grouped by date, and confirmed rename, delete, and clear actions. New chats start
with four working prompt suggestions. The native Streamlit chat composer stays
available while scrolling; Gemini responses support Markdown, sources, and safe
regeneration. NOVA reports actual calculator and web-search activity while it
works. Conversation messages and source links remain in the SQLite database.

## Run tests

Install the development dependencies and run the offline test suite:

```powershell
python -m pip install -r requirements-dev.txt
python -m pytest -q
python -m compileall -q app.py config.py agent database
```

The tests mock Gemini and search responses, so they do not require a Gemini API
key or live web access. GitHub Actions runs the test suite on pushes and pull
requests.

## Technology stack

- Python 3.10 or later
- Google's official `google-genai` SDK for Gemini answers and tool selection
- Streamlit for the chat interface
- DuckDuckGo metasearch through `ddgs` for web search
- SQLite for saved conversations
- Docker and Docker Compose for containerized deployment

## Environment configuration

Copy `.env.example` to `.env`, then configure:

```ini
GEMINI_API_KEY=your_gemini_api_key_here
GEMINI_MODEL=gemini-3.5-flash-lite
NOVA_DATABASE_PATH=nova.sqlite3
NOVA_PORT=8501
```

Keep `.env` private. It is excluded from Git and Docker build contexts. NOVA
starts without a key and shows a warning, but it cannot answer questions until
a key is configured. Gemini 2.5 model access can depend on prior usage of the
model by the Google AI Studio project; if this model is unavailable to your
project, set `GEMINI_MODEL` to a model your project can use.

For local development, `NOVA_DATABASE_PATH` defaults to `nova.sqlite3` in the
project directory. Docker Compose overrides it to `/data/nova.sqlite3` inside a
persistent named volume.

## Run with Docker

Install Docker Engine and Docker Compose, then build and start NOVA:

```powershell
docker compose up --build -d
docker compose ps
```

Open <http://localhost:8501>. Check the application logs with:

```powershell
docker compose logs -f nova
```

The container runs as an unprivileged user. Its health check calls Streamlit's
`/_stcore/health` endpoint. The Compose service restarts unless stopped and
mounts the named `nova-data` volume at `/data`.

To restart the service or rebuild after code changes:

```powershell
docker compose restart nova
docker compose up --build -d
```

The database survives both commands and `docker compose down` followed by
`docker compose up -d`. **Do not run `docker compose down -v`** if you want to
keep the named volume; `-v` removes the database volume. The volume stays on the
Docker host's disk, so back it up before removing or replacing that disk.

To check persistence manually, create a chat in NOVA, restart the container,
and confirm that the chat is still listed. Then run `docker compose down`, start
it again, and confirm the chat remains. `docker compose ps` should show the
service as healthy after startup.

Compose reads `.env` for variable substitution and passes only the configured
values into the container. If `GEMINI_API_KEY` is absent, the app still starts
and reports that a key is needed. For a different host port, set `NOVA_PORT` in
`.env`; the container continues to listen on port 8501.

## AWS EC2 deployment guide

This is a small personal demo deployment. NOVA has no sign-in screen and the
direct Streamlit connection is HTTP, so keep port 8501 restricted to your own
public IP. AWS security groups act as an instance firewall; allow SSH only from
your IP and demo traffic only from your IP. [AWS security group guidance](https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/security-group-rules-reference.html)

### 1. Launch an instance

- Choose Ubuntu Server 24.04 LTS.
- A `t3.small` (2 vCPUs, 2 GiB memory) is a reasonable starting point for a
  small demo because model inference happens through the Gemini API. Increase
  memory if you run into resource pressure. [AWS T3 specifications](https://aws.amazon.com/ec2/instance-types/t3/)
- Select an EBS root volume with enough room for Ubuntu, Docker images, and the
  SQLite volume (16 GiB or more is a practical starting point).
- Create or select an EC2 key pair and save its private key securely.
- In the security group, add inbound TCP 22 from **My IP** and TCP 8501 from
  **My IP** for direct demo access. Do not open port 8501 to `0.0.0.0/0`.

Instance prices vary by region and can change. Check the current AWS pricing
before launching; this guide does not create resources.

### 2. Connect over SSH

From a terminal with your downloaded key file:

```bash
chmod 400 nova-demo.pem
ssh -i nova-demo.pem ubuntu@EC2_PUBLIC_IP
```

Ubuntu's default SSH user is `ubuntu`. Keep the private key off GitHub and do
not copy it into the project directory.

### 3. Install Docker Engine and Compose

Use Docker's official apt repository instructions for Ubuntu. The following
commands set up its signing key and repository, then install Docker Engine and
the Compose plugin:

```bash
sudo apt update
sudo apt install -y ca-certificates curl
sudo install -m 0755 -d /etc/apt/keyrings
sudo curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
sudo chmod a+r /etc/apt/keyrings/docker.asc
sudo tee /etc/apt/sources.list.d/docker.sources <<EOF
Types: deb
URIs: https://download.docker.com/linux/ubuntu
Suites: $(. /etc/os-release && echo "${UBUNTU_CODENAME:-$VERSION_CODENAME}")
Components: stable
Architectures: $(dpkg --print-architecture)
Signed-By: /etc/apt/keyrings/docker.asc
EOF
sudo apt update
sudo apt install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
sudo docker run hello-world
sudo docker compose version
```

Docker's Ubuntu installation guide is the source for the repository setup and
packages above. [Install Docker Engine on Ubuntu](https://docs.docker.com/engine/install/ubuntu/)
The `docker` group grants root-equivalent access; for a simple demo, run Docker
commands with `sudo` unless you deliberately choose that access model.

### 4. Get the project and configure the key

Clone the repository after you have pushed it to GitHub, or transfer the project
files to the instance. Do not transfer a developer's `.env` file.

```bash
git clone https://github.com/YOUR-USERNAME/NOVA.git
cd NOVA
cp .env.example .env
nano .env
chmod 600 .env
```

Put the Gemini API key in `.env` on the instance. Do not put it in the Dockerfile,
Compose file, shell command history, Git, or a public issue. Docker Compose
passes it as a runtime environment variable; users with root or Docker daemon
access on the instance can inspect container configuration, so restrict server
access. A production deployment should inject secrets from a managed secret
store such as AWS Systems Manager Parameter Store or Secrets Manager.

### 5. Start and open NOVA

```bash
sudo docker compose up --build -d
sudo docker compose ps
sudo docker compose logs --tail=100 nova
```

Wait for the health status to become `healthy`, then open
`http://EC2_PUBLIC_IP:8501` from an IP allowed by the security group.

### 6. Restart and update

The Compose restart policy starts NOVA again if the container stops. To restart
or update after pulling code changes:

```bash
sudo docker compose restart nova
git pull
sudo docker compose up --build -d
```

The named Docker volume keeps the SQLite database through container recreation.
It resides on the EC2 host's EBS storage and will not protect data if that disk
is deleted or the instance is terminated without retaining its volume. Back up
the database volume before replacing the host. Avoid `docker compose down -v`.

### HTTPS for a future public deployment

Direct port 8501 is for a restricted demo and does not provide HTTPS. For a
public deployment, use a domain and TLS-enabled reverse proxy such as Caddy or
Nginx with a managed certificate, restrict the app port to localhost behind the
proxy, and allow only the required 80/443 traffic through the security group.
Add authentication before making a personal assistant publicly reachable.

Docker also documents that published container ports can bypass host `ufw`
rules, so use the AWS security group as the outer network boundary and verify
the host firewall separately. [Docker firewall notes](https://docs.docker.com/engine/install/ubuntu/#firewall-limitations)

## How agent tool calling works

1. NOVA sends the user's question, recent chat context, and the available tool
   description to the model.
2. The model either answers directly or returns a structured calculator or web
   search call.
3. Python validates and executes the named tool from an explicit allow-list.
4. NOVA sends the tool result back to the model, which writes the final answer.

The calculator parses arithmetic expressions and only permits basic numeric
operations. It does not execute Python code or shell commands. Web search uses
the `ddgs` metasearch library. Search results are treated as untrusted input,
and result links appear in a Sources section below search based answers.

## Project files

- `app.py` displays the styled chat interface, conversation navigation, loading
  and error states, tool-use labels, and saved source links.
- `config.py` reads the API key and model name from environment variables.
- `agent/brain.py` runs the model and tool-call loop.
- `agent/tools.py` describes the calculator and search tools to the model and
  safely dispatches calls.
- `database/db_manager.py` creates the SQLite tables and stores conversations,
  messages, and search source links.
- `database/` contains NOVA's database package.
- `requirements.txt` lists the Python packages needed to run the app.
- `requirements-dev.txt` adds the test runner to the application dependencies.
- `Dockerfile`, `.dockerignore`, and `docker-compose.yml` build and run NOVA with
  a persistent SQLite volume.
- `tests/` contains offline tests for tool behavior, agent handoff, and SQLite.
- `.github/workflows/tests.yml` runs tests automatically on GitHub.
- `CONTRIBUTING.md` describes the local checks and pull request expectations.
- `.env.example` documents the configuration variable names without containing
  a real secret.

## GitHub setup

The local repository in this workspace is initialized on the `main` branch.
It has not been committed or connected to a GitHub remote.

1. Review `git status` and confirm `.env` and `nova.sqlite3` are ignored.
2. Stage and commit the project: `git add .` then `git commit -m "Prepare NOVA project"`.
3. Create an empty repository on GitHub, then connect and push it:

   ```powershell
   git remote add origin https://github.com/YOUR-USERNAME/NOVA.git
   git push -u origin main
   ```

Docker and AWS deployment preparation are the final planned stage.
