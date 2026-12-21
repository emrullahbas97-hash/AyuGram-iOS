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


if __name__ == '__main__':
    cmd = sys.argv[1] if len(sys.argv) > 1 else 'bootstrap'
    if cmd == 'bootstrap':
        bootstrap()
    else:
        sys.exit('bilinmeyen komut: %s' % cmd)
