# 매일 암호화 백업 (T-04, ADR-003·ADR-010). Railway cron 서비스로 실행하고 끝나면 종료한다.
FROM postgres:16-alpine
RUN apk add --no-cache age aws-cli bash coreutils
COPY backup.sh restore.sh /usr/local/bin/
RUN chmod +x /usr/local/bin/backup.sh /usr/local/bin/restore.sh
ENTRYPOINT []
CMD ["backup.sh"]
