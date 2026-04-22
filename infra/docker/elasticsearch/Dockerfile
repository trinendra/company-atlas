FROM docker.elastic.co/elasticsearch/elasticsearch:8.13.4

# Install analysis plugins needed for locale-specific analyzers.
# These are required for kuromoji_tokenizer (JP) and smartcn_tokenizer (CN).
RUN bin/elasticsearch-plugin install --batch analysis-kuromoji && \
    bin/elasticsearch-plugin install --batch analysis-smartcn

