import os,sys
os.environ.setdefault('OPENBLAS_NUM_THREADS','1')
if os.name!='nt' and 'SSL_CERT_FILE' not in os.environ:
    # The bundled Linux runtime does not know where this distribution keeps its certificates.
    import ssl,certifi
    if not ssl.create_default_context().get_ca_certs():
        os.environ['SSL_CERT_FILE'] = certifi.where()
from overdrive.app import run
if len(sys.argv)==1:
    sys.argv.append('--audio')
run()
