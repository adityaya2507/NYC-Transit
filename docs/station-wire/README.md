# CX-47 · Station revalidation on a Gunicorn connection

From the repository root on Linux with the pinned dependencies, run
`python docs/station-wire/check.py`. The script starts one Gunicorn worker
with eight threads, matching the worker settings in render.yaml. It uses a
temporary Unix socket and a minimal child environment. Django's WSGI factory
loads the project middleware directly so feed warmups in nyctransit/wsgi.py
do not run. No TCP port, account or external database is required.

The first GET reads the identity catalog and saves its weak ETag. The next
four requests alternate matching and obsolete tags. All five must use the
same connection. The 304s must omit Content-Length, Transfer-Encoding and
Content-Encoding. Each following 200 must have the right length and decode
to the original bytes. All five responses must require revalidation and
vary on Accept-Encoding.

A checkout without collected static assets can emit a “No directory at static/”
warning. This check uses only the Django catalog endpoint. No static files are
needed. Check the script exit code for the result.

## Local results at baae79c

Gunicorn 27.0.1 with Django 6.1.2 and the station code merged in #186.

| Encoding | Obsolete tag, 200 body bytes | Matching tag, 304 body bytes |
| --- | ---: | ---: |
| gzip | 12,901 | 0 |
| identity | 117,244 | 0 |

Gzip padding varies. These are body sizes from one run, excluding headers.
In a separate temporary source tree, substituting only myapp/stations.py
from 8cd3d06 failed the first 304 check on Content-Length as expected.
Use this check when upgrading Django or Gunicorn. An upstream proxy may
change headers, so this cannot verify production behavior. No runtime or
deployment change. Revert this check through review if needed.
