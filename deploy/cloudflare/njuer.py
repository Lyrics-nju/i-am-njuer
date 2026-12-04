from traceback import format_exc
from urllib.parse import urlsplit

from workers import DurableObject, Response, WorkerEntrypoint, wsgi
from pyodide.ffi import create_proxy

from cloud_auth import prepare, prepared_auth
from community import app
from db import rollback_requested, storage_context
from seed import initialize


class RequestRollback(Exception):
    pass


class Store(DurableObject):
    async def fetch(self, req):
        secret = getattr(self.env,'NJU_SECRET',None)
        if not secret:
            return Response('等待部署配置。',status=503)
        body = await req.bytes() if req.body else b''
        app.config['SECRET_KEY'] = str(secret)
        app.config['PROPAGATE_EXCEPTIONS'] = getattr(self.env,'NJU_VALIDATE',None) == '1'
        storage = self.ctx.storage
        storage_token = storage_context.set(storage)
        rollback_token = rollback_requested.set(False)
        response = None
        auth = None
        if str(req.method) == 'POST' and urlsplit(req.url).path == '/auth' and storage.kv.get('schema-initialized'):
            auth = await prepare(app,req,self.env,body,storage)
        auth_token = prepared_auth.set(auth)

        def run():
            nonlocal response
            if not storage.kv.get('schema-initialized'):
                initialize()
                storage.kv.put('schema-initialized',True)
            response = wsgi.process_request(app,req,self.env,body)
            if rollback_requested.get():
                raise RequestRollback('Rolling back failed application transaction')

        callback = create_proxy(run)
        try:
            try:
                storage.transactionSync(callback)
            except Exception:
                if response is None or not rollback_requested.get():
                    raise
            return response
        finally:
            callback.destroy()
            prepared_auth.reset(auth_token)
            rollback_requested.reset(rollback_token)
            storage_context.reset(storage_token)


class Default(WorkerEntrypoint):
    async def fetch(self, req):
        gate = getattr(self.env,'NJU_VALIDATION_KEY',None)
        validating = getattr(self.env,'NJU_VALIDATE',None) == '1'
        if validating and (not gate or req.headers.get('X-NJU-Validation-Key') != gate):
            return Response('部署验收中。',status=503,headers={'cache-control':'no-store'})
        if urlsplit(req.url).path.startswith('/static/'):
            return await self.env.ASSETS.fetch(req)
        try:
            return await self.env.STORE.getByName('njuer-validation' if validating else 'njuer-production').fetch(req)
        except Exception:
            if validating and req.headers.get('X-NJU-Validation-Key') == gate:
                return Response(format_exc(),status=500,headers={'cache-control':'no-store','content-type':'text/plain; charset=utf-8'})
            return Response('服务暂时无法访问。',status=503)
