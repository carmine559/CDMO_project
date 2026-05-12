FROM python:3.12-slim-bullseye

# Install system dependencies
RUN apt-get update && apt-get install -y \
    wget \
    unzip \
    build-essential \
    libgl1 \
    libegl1 \
    && rm -rf /var/lib/apt/lists/*


# Install MiniZinc
RUN wget https://github.com/MiniZinc/MiniZincIDE/releases/download/2.7.5/MiniZincIDE-2.7.5-bundle-linux-x86_64.tgz \
    && tar -xzf MiniZincIDE-2.7.5-bundle-linux-x86_64.tgz \
    && mv MiniZincIDE-2.7.5-bundle-linux-x86_64 /opt/minizinc \
    && ln -s /opt/minizinc/bin/minizinc /usr/local/bin/minizinc \
    && rm MiniZincIDE-2.7.5-bundle-linux-x86_64.tgz
    

# Set working directory
WORKDIR /app

# Copy requirements first (for better caching)
COPY requirements.txt* ./

# Install Python dependencies
RUN pip install --no-cache-dir \
    ortools \
    python-sat \
    numpy \
    scipy \
    && if [ -f requirements.txt ]; then pip install --no-cache-dir -r requirements.txt; fi

# Copy project files (excluding virtual environments via .dockerignore)
COPY . .

# Create results directories
RUN mkdir -p res/CP res/MIP res/SAT

# Set environment variables
ENV PYTHONPATH=/app
ENV PATH="/opt/minizinc/bin:${PATH}"

CMD ["bash"]