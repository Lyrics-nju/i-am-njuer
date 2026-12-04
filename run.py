import os

from community import app
from waitress import serve

if __name__ == '__main__':
    port = int(os.getenv('NJU_PORT','8091'))
    print(f'I am NJUer http://127.0.0.1:{port}',flush=True)
    serve(app,host='127.0.0.1',port=port,max_request_body_size=50*1024*1024)
