import 'dart:convert';
import 'dart:io';
import 'dart:typed_data';

import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:http/http.dart' as http;

typedef RowData = Map<String, dynamic>;
const site = 'https://medicine-timing.onrender.com';

class Api {
  bool remember = true;
  bool background = false;
  final vault = const FlutterSecureStorage();
  final client = HttpClient()..connectionTimeout = const Duration(seconds: 20);
  final cookies = <String, String>{};
  RowData options = {};
  bool get signed => cookies.containsKey('sessionid');
  Future<void> restore() async {
    final raw = await vault.read(key: 'session');
    if (raw != null) cookies.addAll(Map<String, String>.from(jsonDecode(raw)));
  }

  Future<void> clear() async {
    cookies.clear();
    await vault.delete(key: 'session');
  }

  Future<dynamic> call(
    String path, {
    String method = 'GET',
    RowData? body,
    String? photo,
    bool form = false,
    bool image = false,
  }) async {
    final uri = Uri.parse('$site/${form || image ? "" : "api/v1/"}$path');
    final req = await client.openUrl(method, uri);
    req.followRedirects = false;
    req.headers.set('Origin', site);
    for (final e in cookies.entries) {
      req.cookies.add(Cookie(e.key, e.value));
    }
    if (cookies.containsKey('csrftoken')) {
      req.headers.set('X-CSRFToken', cookies['csrftoken']!);
    }
    if (photo != null) {
      final m = http.MultipartRequest(method, uri);
      body!.forEach((k, v) {
        if (v is List) {
          for (final day in v) {
            m.files.add(http.MultipartFile.fromString(k, day.toString()));
          }
        } else {
          m.fields[k] = v?.toString() ?? "";
        }
      });
      m.files.add(await http.MultipartFile.fromPath('upload', photo));
      final stream = m.finalize();
      req.headers.set('content-type', m.headers['content-type']!);
      req.contentLength = m.contentLength;
      await req.addStream(stream);
    } else if (body != null) {
      req.headers.contentType = form
          ? ContentType(
              'application',
              'x-www-form-urlencoded',
              charset: 'utf-8',
            )
          : ContentType.json;
      // WSGI requires an explicit content length for JSON and form bodies.
      final encoded = utf8.encode(
        form ? Uri(queryParameters: body).query : jsonEncode(body),
      );
      req.contentLength = encoded.length;
      req.add(encoded);
    }
    final response = await req.close().timeout(const Duration(seconds: 65));
    final bytes = await response
        .timeout(const Duration(seconds: 25))
        .fold(BytesBuilder(), (b, v) => b..add(v));
    var changed = false;
    for (final c in response.cookies) {
      if (!['sessionid', 'csrftoken'].contains(c.name)) continue;
      changed = true;
      if (c.value.isEmpty) {
        cookies.remove(c.name);
      } else {
        cookies[c.name] = c.value;
      }
    }
    if (changed && remember) {
      await vault.write(key: 'session', value: jsonEncode(cookies));
    }
    final code = response.statusCode;
    if (code == 429) throw 'Too many attempts. Please wait before retrying.';
    if (code >= 500) throw 'Service unavailable. Refresh before trying again.';
    if (form && code == 302) {
      return Uri.parse(response.headers.value('location')!).path +
          (response.headers.value('location')!.contains('?check=1')
              ? '?check=1'
              : '');
    }
    if (image &&
        code == 200 &&
        response.headers.contentType?.primaryType == 'image') {
      return bytes.takeBytes();
    }
    if (form || image || code >= 300 && code < 400) {
      throw 'Check your entries and try again.';
    }
    if (code == 403 && path == 'auth/login/') {
      final detail = response.headers.contentType?.subType == 'json'
          ? jsonDecode(utf8.decode(bytes.takeBytes()))
          : null;
      if (detail is Map && detail['detail'] == 'Invalid member credentials.') {
        throw 'Check your member email and password. If you forgot your password, go back and select Forgot password.';
      }
      throw 'The server could not verify this sign-in request. Please try again.';
    }
    if (code == 403) {
      if (!background) await clear();
      throw 'Please sign in again.';
    }
    if (code == 204) return null;
    final data = jsonDecode(utf8.decode(bytes.takeBytes()));
    if (code >= 400) {
      if (data is Map && data.isNotEmpty) {
        throw '${data.keys.first}: ${data.values.first}';
      }
      throw 'Request declined. Refresh and check your entries.';
    }
    return data;
  }

  Future<void> init() async {
    options = await call('auth/login/');
  }

  Future<void> post(String path, RowData data) async {
    await call(path, method: 'POST', body: data);
  }

  Future<void> submit(
    String path,
    Map<String, String> data,
    String target,
  ) async {
    final actual = await call(path, method: 'POST', body: data, form: true);
    if (actual != target) {
      throw 'Request declined. Check details or verification code.';
    }
  }

  Future<List<RowData>> list(String route) async {
    final rows = <RowData>[];
    int n = 1;
    while (true) {
      final result = await call(
        '$route${route.contains("?") ? "&" : "?"}page=$n',
      );
      rows.addAll((result['results'] as List).cast<RowData>());
      if (result['next'] == null) return rows;
      n++;
    }
  }
}
