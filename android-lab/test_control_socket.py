import base64
import io
import json
import struct
import unittest
from control_socket import accept_key,receive,send


def client_frame(value,opcode=1):
    payload=json.dumps(value).encode() if opcode==1 else value
    mask=b'abcd'
    header=bytes((128|opcode,128|len(payload))) if len(payload)<126 else bytes((128|opcode,254))+struct.pack('>H',len(payload))
    return header+mask+bytes(v^mask[i%4] for i,v in enumerate(payload))

class ControlFrameTests(unittest.TestCase):
    def test_rfc_handshake_and_invalid_key(self):
        self.assertEqual(accept_key('dGhlIHNhbXBsZSBub25jZQ=='),'s3pPLMBiTxaQ9kYGzzhZRbK+xOo=')
        with self.assertRaises(ValueError):accept_key('bad')
    def test_masked_text_and_extended_lengths(self):
        for value in [{'id':1,'args':{'action':'touch','phase':'up','x':719,'y':1279}},{'value':'x'*200}]:
            opcode,payload=receive(io.BytesIO(client_frame(value)))
            self.assertEqual(opcode,1);self.assertEqual(json.loads(payload),value)
    def test_unmasked_fragmented_and_oversized_messages_refused(self):
        for raw in [b'\x81\x00',b'\x01\x80',b'\x81\xff',b'\x81\xfe'+struct.pack('>H',4097)]:
            with self.assertRaises(ValueError):receive(io.BytesIO(raw))
    def test_reply_has_no_client_mask(self):
        output=io.BytesIO();send(output,{'id':1,'ok':True});data=output.getvalue()
        self.assertEqual(data[0],129);self.assertFalse(data[1]&128);self.assertEqual(json.loads(data[2:]),{'id':1,'ok':True})

if __name__=='__main__':unittest.main()
