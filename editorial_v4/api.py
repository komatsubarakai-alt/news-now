from http.client import HTTPSConnection
import json

def dump(x):return json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(",",":"))
def encode(x):return dump(x)
def sha(x):return hashlib.sha256(x).hexdigest()
def http_api(secret,endpoint,body):
    if endpoint not in ('/v1/responses/input_tokens','/v1/responses'):raise ValueError('invalid endpoint')
    conn=HTTPSConnection('api.openai.com',timeout=60)
    try:
        conn.request('POST',endpoint,body=encode(body).encode(),
                     headers={'Content-Type':'application/json','Authorization':'Bearer '+secret})
        r=conn.getresponse()
        if r.status!=200:
            # No free-form API error text is ever printed or stored.
            try:
                body_error=json.loads(r.read(12000)).get("error",{})
                code=body_error.get("code")
                param=body_error.get("param")
            except (ValueError,TypeError,AttributeError):
                code=param=None
            fixed_codes={"unsupported_parameter","unsupported_value","invalid_value","invalid_request_error",
                         "invalid_json_schema","insufficient_quota","model_not_found","context_length_exceeded",
                         "invalid_api_key","rate_limit_exceeded","missing_required_parameter","unknown_parameter"}
            fixed_params={"model","text","text.format","reasoning","reasoning.effort","service_tier","input",
                          "instructions","max_output_tokens","store","format"}
            raise RuntimeError("provider_http|"+str(r.status)+"|"+(code if isinstance(code,str) and code in fixed_codes else "other")+
                               "|"+(param if isinstance(param,str) and param in fixed_params else "other"))
        return json.loads(r.read(500_000))
    finally:conn.close()
