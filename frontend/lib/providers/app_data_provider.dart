
import 'package:flutter/material.dart';
import '../models/booking.dart';
import '../models/customer.dart';
import '../models/inventory_item.dart';
import '../models/payment.dart';
import '../services/api_service.dart';

class AppDataProvider extends ChangeNotifier {
  List<Customer> customers = [];
  List<InventoryItem> inventory = [];
  List<Booking> bookings = [];
  List<Payment> payments = [];

  bool isLoading = false;
  String? loadError;

  Future<void> refreshFromBackend(ApiService api) async {
    isLoading = true;
    loadError = null;
    notifyListeners();

    try {
      final results = await Future.wait([
        api.fetchCustomers(),
        api.fetchInventory(),
        api.fetchBookings(),
        api.fetchPayments(),
      ]);

      final rawCustomers = results[0];
      final rawInventory = results[1];
      final rawBookings = results[2];
      final rawPayments = results[3];

      final rawBookingItems = List<Map<String, dynamic>>.from(
        await api.fetchRaw('/booking-items/') as List,
      );

      final rawReturns = List<Map<String, dynamic>>.from(
        await api.fetchRaw('/returns/') as List,
      );

      // ---- Lookup maps ----
      final customerNameById = {
        for (final c in rawCustomers)
          c['customer_id'] as int: c['name'] as String,
      };

      final itemNameById = {
        for (final i in rawInventory)
          i['item_id'] as int: i['item_name'] as String,
      };

      // ---- Customers ----
      final newCustomers = <Customer>[];

      for (final c in rawCustomers) {
        final aliasRes = await api.fetchRaw(
          '/customers/${c['customer_id']}/aliases',
        );

        final aliasNames = (aliasRes as List)
            .map((a) => a['alias_name'] as String)
            .toList();

        newCustomers.add(
          Customer(
            id: c['customer_id'].toString(),
            name: c['name'] as String,
            aliases: aliasNames,
            phone: c['phone'] as String? ?? '',
          ),
        );
      }

      customers = newCustomers;

      // ---- Inventory ----
      // available_quantity represents total owned stock.
      // Booked and remaining quantities are calculated separately.

      final activeBookingIds = rawBookings
          .where((b) {
            final status =
                (b['status'] ?? '').toString().toLowerCase();

            return status != 'cancelled' && status != 'canceled';
          })
          .map((b) => b['booking_id'] as int)
          .toSet();

      inventory = rawInventory.map((i) {
        final itemId = i['item_id'] as int;

        final bookedQty = rawBookingItems
            .where(
              (bi) =>
                  bi['item_id'] == itemId &&
                  activeBookingIds.contains(bi['booking_id']),
            )
            .fold<int>(
              0,
              (sum, bi) =>
                  sum + ((bi['quantity'] as num?)?.toInt() ?? 0),
            );

        return InventoryItem(
          id: itemId.toString(),
          inventoryCode: (i['inventory_code'] ?? '').toString(),
          name: (i['item_name'] ?? '').toString(),
          kannadaName: i['item_name_kn'] as String?,
          totalQty: (i['available_quantity'] as num?)?.toInt(),
          rentalPrice: (i['rental_price'] as num?)?.toDouble(),
          unit: (i['unit'] ?? 'unit').toString(),
          isService: i['is_service'] == true,
          bookedQty: bookedQty,
        );
      }).toList();

      // ---- Payments ----
      final customerIdByBookingId = {
        for (final b in rawBookings)
          b['booking_id'] as int: b['customer_id'] as int,
      };

      payments = rawPayments.map((p) {
        final bookingId = p['booking_id'] as int;
        final custId = customerIdByBookingId[bookingId];

        return Payment(
          id: p['payment_id'].toString(),
          bookingId: bookingId.toString(),
          customerName: custId != null
              ? (customerNameById[custId] ?? 'Unknown')
              : 'Unknown',
          amount: (p['amount'] as num).toDouble(),
          date: DateTime.tryParse(
                p['payment_date'] as String? ?? '',
              ) ??
              DateTime.now(),
          note: p['payment_method'] as String? ?? '',
        );
      }).toList();

      // ---- Bookings ----
      final returnedBookingIds = rawReturns
          .map((r) => r['booking_id'] as int)
          .toSet();

      bookings = rawBookings.map((b) {
        final bookingId = b['booking_id'] as int;
        final custId = b['customer_id'] as int;

        final items = rawBookingItems
            .where((bi) => bi['booking_id'] == bookingId)
            .map(
              (bi) => BookingLineItem(
                itemName:
                    itemNameById[bi['item_id']] ?? 'Unknown item',
                qty: bi['quantity'] as int,
              ),
            )
            .toList();

        final advancePaid = rawPayments
            .where(
              (p) =>
                  p['booking_id'] == bookingId &&
                  p['payment_status'] == 'paid',
            )
            .fold<double>(
              0.0,
              (sum, p) => sum + (p['amount'] as num).toDouble(),
            );

        final eventDate = DateTime.tryParse(
              b['event_date'] as String? ?? '',
            ) ??
            DateTime.now();

        BookingStatus status;

        final bookingStatus =
            (b['status'] ?? '').toString().toLowerCase();

        if (bookingStatus == 'cancelled' ||
            bookingStatus == 'canceled') {
          status = BookingStatus.cancelled;
        } else if (eventDate.isBefore(
          DateTime.now().subtract(const Duration(days: 1)),
        )) {
          status = BookingStatus.completed;
        } else {
          status = BookingStatus.upcoming;
        }

        return Booking(
          id: bookingId.toString(),
          customerId: custId.toString(),
          customerName: customerNameById[custId] ?? 'Unknown',
          eventDate: eventDate,
          items: items,
          advancePaid: advancePaid,
          totalAmount: (b['total_amount'] as num).toDouble(),
          status: status,
          returned: returnedBookingIds.contains(bookingId),
        );
      }).toList();

      isLoading = false;
    } catch (e) {
      isLoading = false;
      loadError = e.toString();
    }

    notifyListeners();
  }

  // ---- Derived / read helpers ----

  List<Booking> get todaysBookings {
    final now = DateTime.now();

    return bookings
        .where(
          (b) =>
              b.eventDate.year == now.year &&
              b.eventDate.month == now.month &&
              b.eventDate.day == now.day,
        )
        .toList();
  }

  List<Booking> get upcomingBookings => bookings
      .where(
        (b) =>
            b.status == BookingStatus.upcoming &&
            b.eventDate.isAfter(
              DateTime.now().subtract(const Duration(days: 1)),
            ),
      )
      .toList()
    ..sort((a, b) => a.eventDate.compareTo(b.eventDate));

  double get totalPendingBalance => bookings
      .where((b) => b.status != BookingStatus.cancelled)
      .fold(0.0, (sum, b) => sum + b.balanceDue);

  double customerBalance(String customerName) {
    return bookings
        .where(
          (b) =>
              b.customerName.toLowerCase() ==
                  customerName.toLowerCase() &&
              b.status != BookingStatus.cancelled,
        )
        .fold(0.0, (sum, b) => sum + b.balanceDue);
  }
}
