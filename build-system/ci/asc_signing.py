#!/usr/bin/env python3
# AyuGram Faz 3 - App Store Connect API imza yardimcisi.
# Yalnizca API key (p8) ile calisir. App Group / iCloud container OLUSTURAMAZ
# (Apple kisiti: bunlar yalnizca developer portal web oturumuyla yapilir) - onlar
# manuel/baska yolla halledilir. Bu arac: bundle id olusturur, API ile acilabilen
# capability'leri acar (Push, Siri), durum raporlar. Sir basmaz.
import json
import os
import sys
import time
import urllib.request
import urllib.error

import jwt  # PyJWT

BASE = 'https://api.appstoreconnect.apple.com'

TEAM_ID = os.environ.get('APPLE_TEAM_ID', '').strip()
MAIN_BUNDLE = os.environ.get('BUNDLE_ID', 'com.ayugram.app').strip()

# identifier son eki -> portal gorunen adi. Ana uygulama son eki ''.
TARGETS = [
    ('',                               'AyuGram'),
    ('.Share',                         'AyuGram Share'),
    ('.SiriIntents',                   'AyuGram SiriIntents'),
    ('.NotificationContent',           'AyuGram NotificationContent'),
    ('.NotificationService',           'AyuGram NotificationService'),
    ('.Widget',                        'AyuGram Widget'),
    ('.BroadcastUpload',               'AyuGram BroadcastUpload'),
    ('.watchkitapp',                   'AyuGram WatchKit App'),
    ('.watchkitapp.watchkitextension', 'AyuGram WatchKit Extension'),
]

# API ile acilabilen capability'ler. App Groups MANUEL (API atayamaz). iCloud kapali.
MAIN_CAPS = ['PUSH_NOTIFICATIONS', 'SIRIKIT']


def make_token():
    key_id = os.environ['APPLE_API_KEY_ID']
    issuer = os.environ['APPLE_API_ISSUER_ID']
    private_key = os.environ['APPLE_API_KEY_P8']
    return jwt.encode(
        {'iss': issuer, 'iat': int(time.time()), 'exp': int(time.time()) + 600,
         'aud': 'appstoreconnect-v1'},
        private_key, algorithm='ES256', headers={'kid': key_id, 'typ': 'JWT'})


TOKEN = None


def api(method, path, body=None):
    global TOKEN
    if TOKEN is None:
        TOKEN = make_token()
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(BASE + path, data=data, method=method,
                                 headers={'Authorization': 'Bearer ' + TOKEN,
                                          'Content-Type': 'application/json'})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            raw = r.read().decode()
            return r.status, (json.loads(raw) if raw else {})
    except urllib.error.HTTPError as e:
        raw = e.read().decode()
        return e.code, (json.loads(raw) if raw else {})


def find_bundle(identifier):
    status, body = api('GET', '/v1/bundleIds?limit=200&filter[identifier]=%s' % identifier)
    if status != 200:
        return None
    for b in body.get('data', []):
        if b.get('attributes', {}).get('identifier') == identifier:
            return b
    return None


def ensure_bundle(identifier, name, report):
    existing = find_bundle(identifier)
    if existing:
        report.append('bundleId OK (var): %s' % identifier)
        return existing['id']
    attrs = {'identifier': identifier, 'name': name, 'platform': 'IOS'}
    if TEAM_ID:
        attrs['seedId'] = TEAM_ID
    status, body = api('POST', '/v1/bundleIds',
                       {'data': {'type': 'bundleIds', 'attributes': attrs}})
    if status in (200, 201):
        report.append('bundleId OLUSTURULDU: %s' % identifier)
        return body['data']['id']
    report.append('bundleId HATA (%d) %s: %s' % (status, identifier, json.dumps(body)[:300]))
    return None


def existing_caps(bundle_res_id):
    status, body = api('GET', '/v1/bundleIds/%s/bundleIdCapabilities?limit=200' % bundle_res_id)
    if status != 200:
        return set()
    return {c.get('attributes', {}).get('capabilityType') for c in body.get('data', [])}


def enable_cap(bundle_res_id, cap, have, report, identifier):
    if cap in have:
        report.append('  cap OK (acik): %s @ %s' % (cap, identifier))
        return
    status, body = api('POST', '/v1/bundleIdCapabilities',
                       {'data': {'type': 'bundleIdCapabilities',
                                 'attributes': {'capabilityType': cap},
                                 'relationships': {'bundleId': {'data': {'type': 'bundleIds', 'id': bundle_res_id}}}}})
    if status in (200, 201):
        report.append('  cap ACILDI: %s @ %s' % (cap, identifier))
    else:
        report.append('  cap HATA (%d): %s @ %s: %s' % (status, cap, identifier, json.dumps(body)[:200]))


def bootstrap():
    report = []
    # auth kontrol
    status, body = api('GET', '/v1/apps?limit=1')
    if status != 200:
        report.append('AUTH FAIL HTTP %d: %s' % (status, json.dumps(body)[:300]))
        emit(report)
        sys.exit(1)
    report.append('AUTH OK. team=%s main=%s' % (TEAM_ID or '(yok)', MAIN_BUNDLE))

    for suffix, name in TARGETS:
        identifier = MAIN_BUNDLE + suffix
        res_id = ensure_bundle(identifier, name, report)
        if not res_id:
            continue
        if suffix == '':
            have = existing_caps(res_id)
            for cap in MAIN_CAPS:
                enable_cap(res_id, cap, have, report, identifier)
    report.append('NOT: App Groups (group.%s) ve iCloud API ile atanamaz; App Groups manuel kurulacak, iCloud kapatildi.' % MAIN_BUNDLE)
    emit(report)


def emit(report):
    text = '\n'.join(report)
    print(text)
    summary = os.environ.get('GITHUB_STEP_SUMMARY')
    if summary:
        with open(summary, 'a') as f:
            f.write('### ASC signing bootstrap\n\n')
            for l in report:
                f.write('- ' + l + '\n')


import base64
import subprocess
import tempfile


def _sh(args, inp=None):
    r = subprocess.run(args, input=inp, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    return r.returncode, r.stdout, r.stderr


def decode_profile_entitlements(profile_content_b64):
    """base64 .mobileprovision -> Entitlements dict (openssl smime ile)."""
    der = base64.b64decode(profile_content_b64)
    import plistlib
    tmp = tempfile.mktemp(suffix='.mobileprovision')
    with open(tmp, 'wb') as f:
        f.write(der)
    rc, out, err = _sh(['openssl', 'smime', '-inform', 'der', '-verify', '-noverify', '-in', tmp])
    os.unlink(tmp)
    if rc != 0:
        return None
    return plistlib.loads(out).get('Entitlements', {})


def preflight():
    """Tek seferlik dogrulama: ASC app adi, cert API, profil API ve profile App Group
    girip girmedigini test eder. Gecici cert+profili sonunda temizler. Sir basmaz."""
    report = []
    status, body = api('GET', '/v1/apps?limit=1')
    if status != 200:
        report.append('AUTH FAIL HTTP %d' % status); emit2(report); sys.exit(1)
    report.append('AUTH OK. team=%s' % (TEAM_ID or '(yok)'))

    # 1) ASC app "AyuGram" olusturulabilir mi? (collision / API destegi)
    app_name = os.environ.get('APP_NAME', 'AyuGram')
    main = find_bundle(MAIN_BUNDLE)
    if not main:
        report.append('ASC app testi atlandi: %s bundle id yok' % MAIN_BUNDLE)
    else:
        attrs = {'name': app_name, 'primaryLocale': 'en-US', 'bundleId': MAIN_BUNDLE,
                 'sku': MAIN_BUNDLE}
        payload = {'data': {'type': 'apps', 'attributes': attrs,
                            'relationships': {'bundleId': {'data': {'type': 'bundleIds', 'id': main['id']}}}}}
        st, bd = api('POST', '/v1/apps', payload)
        if st in (200, 201):
            report.append('ASC app OLUSTURULDU: "%s" (id=%s)' % (app_name, bd.get('data', {}).get('id')))
        else:
            errs = '; '.join((e.get('title', '') + ': ' + e.get('detail', '')) for e in bd.get('errors', []))[:400]
            report.append('ASC app POST HTTP %d: %s' % (st, errs or json.dumps(bd)[:300]))

    # 2) APP_GROUPS capability'yi main + Share'e ac (atama degil, sadece toggle)
    for suffix in ('', '.Share'):
        b = find_bundle(MAIN_BUNDLE + suffix)
        if b:
            enable_cap(b['id'], 'APP_GROUPS', existing_caps(b['id']), report, MAIN_BUNDLE + suffix)

    # 3) Cert API: RSA 2048 key + CSR -> IOS_DISTRIBUTION cert
    keydir = tempfile.mkdtemp()
    key_path = os.path.join(keydir, 'dist.key')
    csr_path = os.path.join(keydir, 'dist.csr')
    rc, out, err = _sh(['openssl', 'req', '-new', '-newkey', 'rsa:2048', '-nodes',
                        '-keyout', key_path, '-out', csr_path,
                        '-subj', '/CN=AyuGram Distribution/O=AyuGram/C=US'])
    cert_id = None
    if rc != 0:
        report.append('CSR HATA: %s' % err.decode('utf-8', 'replace')[:200])
    else:
        with open(csr_path) as f:
            csr = f.read()
        for ctype in ('IOS_DISTRIBUTION', 'DISTRIBUTION'):
            st, bd = api('POST', '/v1/certificates',
                         {'data': {'type': 'certificates',
                                   'attributes': {'certificateType': ctype, 'csrContent': csr}}})
            if st in (200, 201):
                cert_id = bd['data']['id']
                report.append('Cert OLUSTURULDU: type=%s id=%s' % (ctype, cert_id))
                break
            else:
                errs = '; '.join((e.get('detail', '')) for e in bd.get('errors', []))[:200]
                report.append('Cert POST (%s) HTTP %d: %s' % (ctype, st, errs))

    # 4) Profil API + App Group profile iciyor mu?
    prof_id = None
    if cert_id and main:
        st, bd = api('POST', '/v1/profiles',
                     {'data': {'type': 'profiles',
                               'attributes': {'name': 'AyuGram Preflight AppStore', 'profileType': 'IOS_APP_STORE'},
                               'relationships': {'bundleId': {'data': {'type': 'bundleIds', 'id': main['id']}},
                                                 'certificates': {'data': [{'type': 'certificates', 'id': cert_id}]}}}})
        if st in (200, 201):
            prof_id = bd['data']['id']
            content = bd['data']['attributes'].get('profileContent', '')
            ent = decode_profile_entitlements(content) if content else None
            if ent is None:
                report.append('Profil OLUSTU (id=%s) ama entitlement cozulemedi' % prof_id)
            else:
                groups = ent.get('com.apple.security.application-groups')
                want = 'group.' + MAIN_BUNDLE
                report.append('Profil OLUSTU. app-groups=%s' % (groups if groups is not None else 'YOK'))
                report.append('>>> App Group "%s" profilde: %s' % (want, 'EVET (API yetti!)' if groups and want in groups else 'HAYIR (manuel/Apple-ID oturumu gerekir)'))
                report.append('Profil entitlement anahtarlari: %s' % ', '.join(sorted(ent.keys())))
        else:
            errs = '; '.join((e.get('detail', '')) for e in bd.get('errors', []))[:300]
            report.append('Profil POST HTTP %d: %s' % (st, errs))

    # 5) Temizlik: gecici profil + cert sil (hesabi kirletme)
    if prof_id:
        st, _ = api('DELETE', '/v1/profiles/%s' % prof_id)
        report.append('Gecici profil silindi (HTTP %d)' % st)
    if cert_id:
        st, _ = api('DELETE', '/v1/certificates/%s' % cert_id)
        report.append('Gecici cert iptal edildi (HTTP %d)' % st)

    emit2(report)


def emit2(report):
    text = '\n'.join(report)
    print(text)
    summary = os.environ.get('GITHUB_STEP_SUMMARY')
    if summary:
        with open(summary, 'a') as f:
            f.write('### ASC preflight\n\n')
            for l in report:
                f.write('- ' + l + '\n')


if __name__ == '__main__':
    cmd = sys.argv[1] if len(sys.argv) > 1 else 'bootstrap'
    if cmd == 'bootstrap':
        bootstrap()
    elif cmd == 'preflight':
        preflight()
    else:
        sys.exit('bilinmeyen komut: %s' % cmd)
