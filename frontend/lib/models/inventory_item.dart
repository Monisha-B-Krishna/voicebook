
class InventoryItem {
  final String id;
  final String inventoryCode;
  final String name;
  final String? kannadaName;

  /// Total owned stock. Null means the quantity has not been specified.
  final int? totalQty;

  /// Rental price per unit. Null means the rate has not been specified.
  final double? rentalPrice;

  final String unit;
  final bool isService;

  /// Quantity currently booked.
  int bookedQty;

  InventoryItem({
    required this.id,
    this.inventoryCode = '',
    required this.name,
    this.kannadaName,
    this.totalQty,
    this.rentalPrice,
    this.unit = 'unit',
    this.isService = false,
    this.bookedQty = 0,
  });

  /// Null means availability cannot be calculated because stock is unknown.
  int? get availableQty {
    if (totalQty == null || isService) return null;
    return (totalQty! - bookedQty).clamp(0, totalQty!);
  }

  /// Utilization is unknown when stock is unspecified.
  double? get utilization {
    if (totalQty == null || totalQty == 0 || isService) return null;
    return (bookedQty / totalQty!).clamp(0.0, 1.0);
  }
}
