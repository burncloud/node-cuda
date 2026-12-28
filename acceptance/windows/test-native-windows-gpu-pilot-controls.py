#!/usr/bin/env python3
"""Offline harness controls; never execute a Windows candidate."""
import os
from datetime import datetime, timezone
import hashlib
from pathlib import Path
import runpy
import sys
import tempfile
import unittest
from unittest.mock import patch

H = runpy.run_path(str(Path(__file__).with_name('test-native-windows-gpu-pilot.py')))

class Controls(unittest.TestCase):
    def test_env_no_inherited_secrets_or_network(self):
        root=Path('/test')
        with patch.dict(os.environ, {'HTTP_PROXY':'not-real','BURNCLOUD_WORKER_TOKEN':'not-real',
                                    'CUDA_VISIBLE_DEVICES':'unselected','PATH':'unsafe'}):
            e=H['isolated_env'](root,root/'dll',root/'windows','GPU-selected')
        self.assertEqual(e['CUDA_VISIBLE_DEVICES'],'GPU-selected')
        self.assertEqual(e['BURNCLOUD_HOST'],'127.0.0.1:0')
        self.assertEqual(e['BURNCLOUD_P2P'],'off')
        self.assertEqual(e['BURNCLOUD_REGISTRY'],'off')
        self.assertNotIn('HTTP_PROXY',e)
        self.assertNotIn('BURNCLOUD_WORKER_TOKEN',e)
        self.assertNotIn('unsafe',e['PATH'])

    def test_explicit_placement_and_real_results(self):
        for modality in ('chat','embed'):
            for positive in (False,True):
                path,payload,verify=H['request_fixture'](None,modality,positive)
                self.assertEqual(payload['options']['num_gpu'],10000 if positive else 0)
                if modality=='chat':
                    self.assertEqual(path,'/api/generate')
                    self.assertEqual(verify({'done':True,'eval_count':3,'response':'Paris'}),3)
                    for invalid in ({'done':True,'eval_count':0,'response':'Paris'},
                                    {'done':False,'eval_count':3,'response':'Paris'},
                                    {'done':True,'eval_count':3,'response':'Rome'}):
                        with self.assertRaises(ValueError):
                            verify(invalid)
                else:
                    self.assertEqual(path,'/api/embed')
                    self.assertEqual(verify({'embeddings':[[.1]*384]}),384)
                    for invalid in ([0]*383,[float('nan')]*384,[True]*384):
                        with self.assertRaises(ValueError):
                            verify({'embeddings':[invalid]})
        with self.assertRaises(ValueError):
            H['request_fixture'](None,'unknown',True)

    def test_native_required(self):
        if sys.platform!='win32':
            with self.assertRaisesRegex(ValueError,'native Windows'):
                H['preflight'](None)

    def test_fixture_digest_and_mapping_refuse_wrong_files(self):
        with tempfile.TemporaryDirectory() as path:
            root=Path(path); runtime=root/'runtime'; runtime.mkdir()
            windows=root/'windows'; windows.mkdir()
            system=windows/'System32'; system.mkdir()
            for name in H['DLLS']:
                (runtime/name).write_bytes(b'wrong')
            (system/'nvcuda.dll').write_bytes(b'mock')
            modules=[{'ModuleName':n,'FileName':str(runtime/n)} for n in H['DLLS']]
            modules.append({'ModuleName':'nvcuda.dll','FileName':str(system/'nvcuda.dll')})
            with self.assertRaisesRegex(ValueError,'exact pinned'):
                H['verify_modules']({'modules':modules}, runtime, windows)
            # In test only replace the expected hash table to prove mapping
            # shape independently of actual proprietary NVIDIA binaries.
            with patch.dict(H['verify_modules'].__globals__['DLLS'],
                            {n:H['sha'](runtime/n) for n in H['DLLS']},clear=True):
                self.assertTrue(H['verify_modules']({'modules':modules},runtime,windows)['driver_mapped'])
                alternate=root/'nvcuda.dll'; alternate.write_bytes(b'mock')
                modules[-1]['FileName']=str(alternate)
                with self.assertRaisesRegex(ValueError,'System32'):
                    H['verify_modules']({'modules':modules},runtime,windows)
                modules[-1]['FileName']=str(system/'nvcuda.dll')
                modules.append(modules[0].copy())
                with self.assertRaisesRegex(ValueError,'duplicate'):
                    H['verify_modules']({'modules':modules},runtime,windows)

R = runpy.run_path(str(Path(__file__).with_name('windows-recipient-preflight.py')))

class PublicRecipientControls(unittest.TestCase):
    def test_expiry_and_not_yet_valid_fail_closed(self):
        now=datetime(2026,12,29,0,0,tzinfo=timezone.utc)
        good="notBefore=Dec 28 23:00:00 2026 GMT\nnotAfter=Dec 30 00:00:00 2026 GMT\n"
        self.assertEqual(R['verify_validity'](good,now,21600)[1].day,30)
        for bad in (good.replace('Dec 30 00:00:00','Dec 28 23:30:00'),
                    good.replace('Dec 30 00:00:00','Dec 29 02:00:00'),
                    good.replace('Dec 28 23:00:00','Dec 29 01:00:00'),
                    good.replace(' GMT',' local'),good+'notAfter=Dec 31 00:00:00 2026 GMT\n'):
            with self.subTest(bad=bad),self.assertRaises(ValueError):
                R['verify_validity'](bad,now,7200)
        for window in (0,7199,True,8*86400):
            with self.assertRaises(ValueError):R['verify_validity'](good,now,window)
    def test_public_only_fingerprint_and_rsa_gate(self):
        now=datetime(2026,12,29,0,0,tzinfo=timezone.utc)
        dates=b'notBefore=Dec 28 23:00:00 2026 GMT\nnotAfter=Dec 30 00:00:00 2026 GMT\n'
        details=b'Public Key Algorithm: rsaEncryption\nPublic-Key: (3072 bit)\n'
        raw=b'-----BEGIN CERTIFICATE-----\nQUJD\n-----END CERTIFICATE-----\n'
        der=b'synthetic DER';fp=hashlib.sha256(der).hexdigest()
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);public=root/'public.pem';public.write_bytes(raw)
            tool=root/'mock-openssl';tool.write_bytes(b'mock only')
            g=R['readiness'].__globals__
            with patch.object(g['subprocess'],'check_output',side_effect=[der,details,dates]) as m:
                report=R['readiness'](tool,public,fp,21600,now)
                self.assertEqual(report['result'],'public-recipient-ready')
                self.assertEqual(report['recipient_certificate_sha256'],fp)
                self.assertNotIn(str(public),str(report))
                self.assertEqual(m.call_count,3)
                for call in m.call_args_list:
                    self.assertEqual(call.args[0][1],'x509')
                    self.assertEqual(call.kwargs['input'],raw)
                    self.assertNotIn('-inkey',call.args[0])
            with patch.object(g['subprocess'],'check_output',return_value=der) as m:
                with self.assertRaisesRegex(ValueError,'fingerprint mismatch'):
                    R['readiness'](tool,public,'a'*64,21600,now)
                self.assertEqual(m.call_count,1)
            with patch.object(g['subprocess'],'check_output',side_effect=[der,details.replace(b'3072',b'2048')]):
                with self.assertRaisesRegex(ValueError,'RSA 3072'):
                    R['readiness'](tool,public,fp,21600,now)
            # Non-public forms are rejected before invoking OpenSSL; no real key is created/read.
            for invalid in (b'not a public certificate',raw+raw,b'-----BEGIN PRIVATE KEY-----\nfake\n-----END PRIVATE KEY-----\n'):
                public.write_bytes(invalid)
                with patch.object(g['subprocess'],'check_output') as m:
                    with self.assertRaisesRegex(ValueError,'public PEM'):
                        R['readiness'](tool,public,fp,21600,now)
                    m.assert_not_called()

if __name__=='__main__':
    unittest.main(verbosity=2)
