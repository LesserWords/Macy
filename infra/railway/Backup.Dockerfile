# Nightly backups on Railway (ADR-045): scripts/backup.sh plus the AWS CLI for S3-compatible buckets.
FROM postgres:18-alpine
RUN apk add --no-cache aws-cli
COPY scripts/backup.sh /usr/local/bin/backup.sh
ENTRYPOINT ["sh", "/usr/local/bin/backup.sh"]
