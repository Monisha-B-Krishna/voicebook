import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import 'providers/app_data_provider.dart';
import 'providers/locale_provider.dart';
import 'providers/owner_auth_provider.dart';
import 'services/api_service.dart';
import 'screens/home_shell.dart';
import 'theme/app_theme.dart';

void main() {
  runApp(const VoiceBookApp());
}

class VoiceBookApp extends StatelessWidget {
  const VoiceBookApp({super.key});

  @override
  Widget build(BuildContext context) {
    return MultiProvider(
      providers: [
        Provider<ApiService>(
          create: (_) => ApiService(),
        ),
        ChangeNotifierProvider<AppDataProvider>(
          create: (_) => AppDataProvider(),
        ),
        ChangeNotifierProvider<LocaleProvider>(
          create: (_) => LocaleProvider(),
        ),
        ChangeNotifierProvider<OwnerAuthProvider>(
          create: (context) {
            final api = context.read<ApiService>();
            final auth = OwnerAuthProvider(api);

            api.onUnauthorized = auth.handleUnauthorized;

            auth.restoreSession();

            return auth;
          },
        ),
      ],
      child: MaterialApp(
        title: 'VoiceBook',
        debugShowCheckedModeBanner: false,
        theme: AppTheme.theme,
        home: const HomeShell(),
      ),
    );
  }
}
