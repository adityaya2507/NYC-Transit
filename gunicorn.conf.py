# Gunicorn reads this file automatically (it sits where Render starts the app).
# Access log lines keep the method, path, status and size but NOT the query string, client
# address or user agent: query strings carry trip start/end points and search text, and the
# address of a rider is not something the logs need to hold.
access_log_format = '"%(m)s %(U)s" %(s)s %(B)s %(M)sms'
