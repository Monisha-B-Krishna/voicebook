import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../providers/app_data_provider.dart';
import '../providers/owner_auth_provider.dart';
import '../services/api_service.dart';
import '../theme/app_theme.dart';

import 'home_screen.dart';
import 'bookings_screen.dart';
import 'customers_screen.dart';
import 'inventory_screen.dart';
import 'reports_screen.dart';
import 'owner_login_screen.dart';

class HomeShell extends StatefulWidget {
  const HomeShell({super.key});

  @override
  State<HomeShell> createState() => _HomeShellState();
}

class _HomeShellState extends State<HomeShell> {
  int _index = 0;
  bool _initialFetchStarted = false;

  void _goToTab(int i) {
    setState(() => _index = i);
  }

  Future<void> _loadBackendData() async {
    if (_initialFetchStarted) return;

    _initialFetchStarted = true;

    final api = context.read<ApiService>();
    await context.read<AppDataProvider>().refreshFromBackend(api);
  }

  @override
  Widget build(BuildContext context) {
    final auth = context.watch<OwnerAuthProvider>();

    if (auth.isRestoring) {
      return const Scaffold(
        body: Center(
          child: CircularProgressIndicator(),
        ),
      );
    }

    if (!auth.isOwner) {
      _initialFetchStarted = false;

      return const OwnerLoginScreen(
        popOnSuccess: false,
      );
    }

    if (!_initialFetchStarted) {
      WidgetsBinding.instance.addPostFrameCallback((_) {
        if (!mounted) return;

        if (context.read<OwnerAuthProvider>().isOwner) {
          _loadBackendData();
        }
      });
    }

    final data = context.watch<AppDataProvider>();

    final screens = [
      HomeScreen(onNavigateTab: _goToTab),
      const BookingsScreen(),
      const CustomersScreen(),
      const InventoryScreen(),
      const ReportsScreen(),
    ];

    return Scaffold(
      body: Column(
        children: [
          if (data.isLoading)
            const LinearProgressIndicator(
              minHeight: 2,
              color: AppTheme.primary,
            ),
          if (data.loadError != null)
            Container(
              width: double.infinity,
              color: AppTheme.danger.withValues(alpha: 0.1),
              padding: const EdgeInsets.symmetric(
                horizontal: 16,
                vertical: 8,
              ),
              child: Text(
                'Could not load data from backend: ${data.loadError}',
                style: const TextStyle(
                  color: AppTheme.danger,
                  fontSize: 12.5,
                ),
              ),
            ),
          Expanded(
            child: IndexedStack(
              index: _index,
              children: screens,
            ),
          ),
        ],
      ),
      bottomNavigationBar: NavigationBar(
        selectedIndex: _index,
        onDestinationSelected: _goToTab,
        backgroundColor: Colors.white,
        indicatorColor: AppTheme.primary.withValues(alpha: 0.12),
        destinations: const [
          NavigationDestination(
            icon: Icon(Icons.home_outlined),
            selectedIcon: Icon(Icons.home),
            label: 'Home',
          ),
          NavigationDestination(
            icon: Icon(Icons.event_note_outlined),
            selectedIcon: Icon(Icons.event_note),
            label: 'Bookings',
          ),
          NavigationDestination(
            icon: Icon(Icons.people_alt_outlined),
            selectedIcon: Icon(Icons.people_alt),
            label: 'Customers',
          ),
          NavigationDestination(
            icon: Icon(Icons.inventory_2_outlined),
            selectedIcon: Icon(Icons.inventory_2),
            label: 'Inventory',
          ),
          NavigationDestination(
            icon: Icon(Icons.bar_chart_outlined),
            selectedIcon: Icon(Icons.bar_chart),
            label: 'Reports',
          ),
        ],
      ),
    );
  }
}
