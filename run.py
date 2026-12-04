import os

from community import app
from waitress import serve

if __name__ == '__main__':
    host = os.getenv('NJU_HOST','127.0.0.1')
    port = int(os.getenv('NJU_PORT') or os.getenv('PORT','8091'))
    print(f'I am NJUer http://{host}:{port}',flush=True)
    serve(app,host=host,port=port,max_request_body_size=50*1024*1024)
