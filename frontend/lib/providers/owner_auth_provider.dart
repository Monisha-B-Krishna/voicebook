import 'package:flutter/foundation.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:dio/dio.dart';

import '../services/api_service.dart';

class OwnerAuthProvider extends ChangeNotifier {
  OwnerAuthProvider(this._api);

  final ApiService _api;
  final FlutterSecureStorage _storage = const FlutterSecureStorage();

  bool isOwner = false;
  bool isLoading = false;
  bool isRestoring = true;

  static const String _tokenKey = 'voicebook_owner_token';

  // Prevent repeated unauthorized responses from triggering
  // multiple logout operations.
  bool _handlingUnauthorized = false;

  Future<void> restoreSession() async {
    isRestoring = true;

    try {
      final token = await _storage.read(key: _tokenKey);

      if (token != null && token.isNotEmpty) {
        _api.authToken = token;
        isOwner = true;
      } else {
        _api.authToken = null;
        isOwner = false;
      }
    } catch (_) {
      isOwner = false;
      _api.authToken = null;
    } finally {
      isRestoring = false;
      notifyListeners();
    }
  }

  Future<String?> login(String username, String password) async {
    isLoading = true;
    notifyListeners();

    try {
      final dio = Dio(
        BaseOptions(
          connectTimeout: const Duration(seconds: 8),
          receiveTimeout: const Duration(seconds: 15),
        ),
      );

      final response = await dio.post(
        '${_api.baseUrl}/auth/login',
        data: {
          'username': username,
          'password': password,
        },
      );

      final token = response.data['access_token'] as String?;

      if (token == null || token.isEmpty) {
        return 'The server did not return an access token.';
      }

      await _storage.write(key: _tokenKey, value: token);

      _api.authToken = token;
      isOwner = true;

      return null;
    } on DioException catch (e) {
      final status = e.response?.statusCode;

      if (status == 401) {
        return 'Invalid username or password.';
      }

      return e.response?.data is Map
          ? (e.response?.data['detail']?.toString() ??
              'Could not connect to VoiceBook.')
          : 'Could not connect to VoiceBook. Check your connection.';
    } catch (e) {
      return 'Login failed: $e';
    } finally {
      isLoading = false;
      notifyListeners();
    }
  }

  // Called when a protected API request returns HTTP 401.
  Future<void> handleUnauthorized() async {
    if (_handlingUnauthorized || !isOwner) return;

    _handlingUnauthorized = true;

    try {
      await _storage.delete(key: _tokenKey);

      _api.authToken = null;
      isOwner = false;

      notifyListeners();
    } finally {
      _handlingUnauthorized = false;
    }
  }

  Future<void> logout() async {
    await _storage.delete(key: _tokenKey);

    _api.authToken = null;
    isOwner = false;

    notifyListeners();
  }
}
