
import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../l10n/app_strings.dart';
import '../models/inventory_item.dart';
import '../providers/app_data_provider.dart';
import '../providers/owner_auth_provider.dart';
import '../services/api_service.dart';
import '../theme/app_theme.dart';
import '../widgets/language_toggle_button.dart';
import 'owner_login_screen.dart';

class InventoryScreen extends StatelessWidget {
  const InventoryScreen({super.key});

  Future<void> _handleOwnerAccess(BuildContext context) async {
    final auth = context.read<OwnerAuthProvider>();

    if (auth.isOwner) {
      final confirm = await showDialog<bool>(
        context: context,
        builder: (dialogContext) => AlertDialog(
          title: const Text('Owner Logout'),
          content: const Text('Do you want to sign out of owner access?'),
          actions: [
            TextButton(
              onPressed: () => Navigator.pop(dialogContext, false),
              child: const Text('Cancel'),
            ),
            FilledButton(
              onPressed: () => Navigator.pop(dialogContext, true),
              child: const Text('Logout'),
            ),
          ],
        ),
      );

      if (confirm == true && context.mounted) {
        await auth.logout();
      }
    } else {
      await Navigator.push(
        context,
        MaterialPageRoute(
          builder: (_) => const OwnerLoginScreen(),
        ),
      );
    }
  }

  Future<void> _showUpdateDialog(
    BuildContext context,
    InventoryItem item,
  ) async {
    final stockController = TextEditingController(
      text: item.totalQty?.toString() ?? '',
    );

    final priceController = TextEditingController(
      text: item.rentalPrice?.toStringAsFixed(2) ?? '',
    );

    bool updateStock = false;
    bool updatePrice = false;
    bool saving = false;

    await showDialog<void>(
      context: context,
      builder: (dialogContext) {
        return StatefulBuilder(
          builder: (context, setDialogState) {
            return AlertDialog(
              title: Text('Update ${item.name}'),
              content: SingleChildScrollView(
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    CheckboxListTile(
                      contentPadding: EdgeInsets.zero,
                      value: updateStock,
                      title: const Text('Update total stock'),
                      onChanged: (value) {
                        setDialogState(() {
                          updateStock = value ?? false;
                        });
                      },
                    ),
                    TextField(
                      controller: stockController,
                      enabled: updateStock,
                      keyboardType: TextInputType.number,
                      decoration: const InputDecoration(
                        labelText: 'Total stock',
                        border: OutlineInputBorder(),
                      ),
                    ),
                    const SizedBox(height: 16),
                    CheckboxListTile(
                      contentPadding: EdgeInsets.zero,
                      value: updatePrice,
                      title: const Text('Update rental price'),
                      onChanged: (value) {
                        setDialogState(() {
                          updatePrice = value ?? false;
                        });
                      },
                    ),
                    TextField(
                      controller: priceController,
                      enabled: updatePrice,
                      keyboardType:
                          const TextInputType.numberWithOptions(
                        decimal: true,
                      ),
                      decoration: InputDecoration(
                        labelText: item.isService
                            ? 'Rental price (₹ per ${item.unit})'
                            : 'Rental price (₹)',
                        border: const OutlineInputBorder(),
                      ),
                    ),
                    const SizedBox(height: 8),
                    const Text(
                      'Stock means total items owned. Availability is '
                      'calculated separately from bookings.',
                      style: TextStyle(fontSize: 12),
                    ),
                  ],
                ),
              ),
              actions: [
                TextButton(
                  onPressed: saving
                      ? null
                      : () => Navigator.pop(dialogContext),
                  child: const Text('Cancel'),
                ),
                FilledButton(
                  onPressed: saving
                      ? null
                      : () async {
                          final stock = int.tryParse(
                            stockController.text.trim(),
                          );

                          final price = double.tryParse(
                            priceController.text.trim(),
                          );

                          if (!updateStock && !updatePrice) {
                            ScaffoldMessenger.of(context).showSnackBar(
                              const SnackBar(
                                content: Text(
                                  'Select something to update.',
                                ),
                              ),
                            );
                            return;
                          }

                          if (updateStock &&
                              (stock == null || stock < 0)) {
                            ScaffoldMessenger.of(context).showSnackBar(
                              const SnackBar(
                                content: Text(
                                  'Enter a valid total stock.',
                                ),
                              ),
                            );
                            return;
                          }

                          if (updatePrice &&
                              (price == null || price < 0)) {
                            ScaffoldMessenger.of(context).showSnackBar(
                              const SnackBar(
                                content: Text(
                                  'Enter a valid rental price.',
                                ),
                              ),
                            );
                            return;
                          }

                          final api = context.read<ApiService>();
                          final dataProvider =
                              context.read<AppDataProvider>();

                          setDialogState(() => saving = true);

                          try {
                            await api.updateInventory(
                              itemId: int.parse(item.id),
                              totalStock: updateStock ? stock : null,
                              rentalPrice: updatePrice ? price : null,
                            );

                            await dataProvider.refreshFromBackend(api);

                            if (!context.mounted) return;

                            Navigator.pop(dialogContext);

                            ScaffoldMessenger.of(context).showSnackBar(
                              const SnackBar(
                                content: Text(
                                  'Inventory updated successfully.',
                                ),
                              ),
                            );
                          } catch (e) {
                            setDialogState(() => saving = false);

                            ScaffoldMessenger.of(context).showSnackBar(
                              SnackBar(
                                content: Text('Update failed: $e'),
                              ),
                            );
                          }
                        },
                  child: saving
                      ? const SizedBox(
                          height: 18,
                          width: 18,
                          child: CircularProgressIndicator(
                            strokeWidth: 2,
                          ),
                        )
                      : const Text('Save changes'),
                ),
              ],
            );
          },
        );
      },
    );

    stockController.dispose();
    priceController.dispose();
  }

  Widget _buildInfo(
    String label,
    String value, {
    Color? color,
    bool bold = false,
  }) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(
          label,
          style: const TextStyle(
            color: AppTheme.textMuted,
            fontSize: 11,
          ),
        ),
        const SizedBox(height: 3),
        Text(
          value,
          style: TextStyle(
            color: color ?? AppTheme.textMuted,
            fontSize: 13,
            fontWeight: bold ? FontWeight.w600 : FontWeight.normal,
          ),
        ),
      ],
    );
  }

  Widget _buildInventoryCard(
    BuildContext context,
    InventoryItem item,
    bool isOwner,
  ) {
    final available = item.availableQty;
    final utilization = item.utilization;

    final lowStock = available != null &&
        item.totalQty != null &&
        item.totalQty! > 0 &&
        available < item.totalQty! * 0.15;

    return Card(
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      if (item.inventoryCode.isNotEmpty)
                        Text(
                          'Item No. ${item.inventoryCode}',
                          style: const TextStyle(
                            color: AppTheme.textMuted,
                            fontSize: 11,
                            fontWeight: FontWeight.w600,
                          ),
                        ),
                      const SizedBox(height: 4),
                      Text(
                        item.name,
                        style: const TextStyle(
                          fontSize: 16,
                          fontWeight: FontWeight.bold,
                        ),
                      ),
                      if (item.kannadaName != null &&
                          item.kannadaName!.trim().isNotEmpty) ...[
                        const SizedBox(height: 3),
                        Text(
                          item.kannadaName!,
                          style: const TextStyle(
                            fontSize: 14,
                            color: AppTheme.textMuted,
                          ),
                        ),
                      ],
                    ],
                  ),
                ),
                if (item.isService)
                  const Chip(
                    label: Text('Service'),
                    visualDensity: VisualDensity.compact,
                  )
                else if (lowStock)
                  Container(
                    padding: const EdgeInsets.symmetric(
                      horizontal: 8,
                      vertical: 3,
                    ),
                    decoration: BoxDecoration(
                      color: AppTheme.danger.withValues(alpha: 0.1),
                      borderRadius: BorderRadius.circular(8),
                    ),
                    child: Text(
                      context.tr('low_stock'),
                      style: const TextStyle(
                        color: AppTheme.danger,
                        fontSize: 11,
                        fontWeight: FontWeight.w600,
                      ),
                    ),
                  ),
              ],
            ),
            const SizedBox(height: 12),
            Text(
              item.rentalPrice == null
                  ? 'Rental price: Not specified'
                  : item.isService
                      ? 'Rental price: ₹${item.rentalPrice!.toStringAsFixed(2)} / ${item.unit}'
                      : 'Rental price: ₹${item.rentalPrice!.toStringAsFixed(2)} / ${item.unit}',
              style: const TextStyle(
                fontWeight: FontWeight.w600,
                color: AppTheme.primary,
              ),
            ),
            const SizedBox(height: 14),
            if (!item.isService && utilization != null) ...[
              ClipRRect(
                borderRadius: BorderRadius.circular(8),
                child: LinearProgressIndicator(
                  value: utilization,
                  minHeight: 10,
                  backgroundColor: AppTheme.surface,
                  color: lowStock
                      ? AppTheme.danger
                      : AppTheme.primary,
                ),
              ),
              const SizedBox(height: 12),
            ],
            if (item.isService)
              _buildInfo(
                'Billing unit',
                item.unit,
              )
            else
              Row(
                mainAxisAlignment: MainAxisAlignment.spaceBetween,
                children: [
                  _buildInfo(
                    context.tr('booked_colon'),
                    '${item.bookedQty}',
                  ),
                  _buildInfo(
                    context.tr('available_colon'),
                    available?.toString() ?? 'Not specified',
                    color: AppTheme.success,
                    bold: true,
                  ),
                  _buildInfo(
                    context.tr('total_colon'),
                    item.totalQty?.toString() ?? 'Not specified',
                  ),
                ],
              ),
            if (isOwner) ...[
              const SizedBox(height: 12),
              Align(
                alignment: Alignment.centerRight,
                child: OutlinedButton.icon(
                  onPressed: () => _showUpdateDialog(context, item),
                  icon: const Icon(Icons.edit, size: 18),
                  label: const Text('Update item'),
                ),
              ),
            ],
          ],
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final data = context.watch<AppDataProvider>();
    final auth = context.watch<OwnerAuthProvider>();

    return Scaffold(
      appBar: AppBar(
        title: Text(context.tr('inventory')),
        actions: [
          IconButton(
            tooltip: auth.isOwner ? 'Owner Logout' : 'Owner Login',
            onPressed: () => _handleOwnerAccess(context),
            icon: Icon(
              auth.isOwner
                  ? Icons.admin_panel_settings
                  : Icons.lock_outline,
            ),
          ),
          const LanguageToggleButton(),
        ],
      ),
      body: SafeArea(
        child: data.isLoading && data.inventory.isEmpty
            ? const Center(child: CircularProgressIndicator())
            : data.loadError != null && data.inventory.isEmpty
                ? Center(
                    child: Padding(
                      padding: const EdgeInsets.all(24),
                      child: Text(
                        'Unable to load inventory:\n${data.loadError}',
                        textAlign: TextAlign.center,
                      ),
                    ),
                  )
                : data.inventory.isEmpty
                    ? const Center(
                        child: Text('No inventory items found.'),
                      )
                    : ListView.builder(
                        padding: const EdgeInsets.all(16),
                        itemCount: data.inventory.length,
                        itemBuilder: (context, i) {
                          return _buildInventoryCard(
                            context,
                            data.inventory[i],
                            auth.isOwner,
                          );
                        },
                      ),
      ),
    );
  }
}
