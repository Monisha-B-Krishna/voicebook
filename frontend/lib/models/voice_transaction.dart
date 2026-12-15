enum TransactionIntent {
  booking,
  payment,
  returnItem,
  query,
  complete,
  cancel,
  inventoryUpdate,
  unknown,
}

TransactionIntent _intentFromString(String? value) {
  switch (value) {
    case 'BOOKING':
      return TransactionIntent.booking;
    case 'PAYMENT':
      return TransactionIntent.payment;
    case 'RETURN':
      return TransactionIntent.returnItem;
    case 'QUERY':
      return TransactionIntent.query;
    case 'COMPLETE':
      return TransactionIntent.complete;
    case 'CANCEL':
      return TransactionIntent.cancel;
    case 'INVENTORY_UPDATE':
      return TransactionIntent.inventoryUpdate;
    default:
      return TransactionIntent.unknown;
  }
}

String _intentToString(TransactionIntent intent) {
  switch (intent) {
    case TransactionIntent.booking:
      return 'BOOKING';
    case TransactionIntent.payment:
      return 'PAYMENT';
    case TransactionIntent.returnItem:
      return 'RETURN';
    case TransactionIntent.query:
      return 'QUERY';
    case TransactionIntent.complete:
      return 'COMPLETE';
    case TransactionIntent.cancel:
      return 'CANCEL';
    case TransactionIntent.inventoryUpdate:
      return 'INVENTORY_UPDATE';
    case TransactionIntent.unknown:
      return 'UNKNOWN';
  }
}

class VoiceTransaction {
  final TransactionIntent intent;
  final String? customerName;
  final String? date;
  final String? item;
  final int? quantity;
  final double? amount;
  final String? paymentType;
  final int? totalStock;
  final double? rentalPrice;
  final String? needsClarification;

  VoiceTransaction({
    required this.intent,
    this.customerName,
    this.date,
    this.item,
    this.quantity,
    this.amount,
    this.paymentType,
    this.totalStock,
    this.rentalPrice,
    this.needsClarification,
  });

  factory VoiceTransaction.fromJson(Map<String, dynamic> json) {
    return VoiceTransaction(
      intent: _intentFromString(json['intent'] as String?),
      customerName: json['customer_name'] as String?,
      date: json['date'] as String?,
      item: json['item'] as String?,
      quantity: (json['quantity'] as num?)?.toInt(),
      amount: (json['amount'] as num?)?.toDouble(),
      paymentType: json['payment_type'] as String?,
      totalStock: (json['total_stock'] as num?)?.toInt(),
      rentalPrice: (json['rental_price'] as num?)?.toDouble(),
      needsClarification: json['needs_clarification'] as String?,
    );
  }

  Map<String, dynamic> toJson() => {
        'intent': _intentToString(intent),
        'customer_name': customerName,
        'date': date,
        'item': item,
        'quantity': quantity,
        'amount': amount,
        'payment_type': paymentType,
        'total_stock': totalStock,
        'rental_price': rentalPrice,
        'needs_clarification': needsClarification,
      };

  VoiceTransaction copyWith({
    TransactionIntent? intent,
    String? customerName,
    String? date,
    String? item,
    int? quantity,
    double? amount,
    String? paymentType,
    int? totalStock,
    double? rentalPrice,
    String? needsClarification,
  }) {
    return VoiceTransaction(
      intent: intent ?? this.intent,
      customerName: customerName ?? this.customerName,
      date: date ?? this.date,
      item: item ?? this.item,
      quantity: quantity ?? this.quantity,
      amount: amount ?? this.amount,
      paymentType: paymentType ?? this.paymentType,
      totalStock: totalStock ?? this.totalStock,
      rentalPrice: rentalPrice ?? this.rentalPrice,
      needsClarification:
          needsClarification ?? this.needsClarification,
    );
  }
}

class VoiceParseResult {
  final String rawTranscript;
  final String entryTimestamp;
  final List<VoiceTransaction> transactions;
  final bool isMultiIntent;
  final String? confidenceNote;
  final int? bookingId;

  VoiceParseResult({
    required this.rawTranscript,
    required this.entryTimestamp,
    required this.transactions,
    required this.isMultiIntent,
    this.confidenceNote,
    this.bookingId,
  });

  factory VoiceParseResult.fromJson(Map<String, dynamic> json) {
    final txnList = (json['transactions'] as List?) ?? [];

    return VoiceParseResult(
      rawTranscript: json['raw_transcript'] as String? ?? '',
      entryTimestamp: json['entry_timestamp'] as String? ?? '',
      transactions: txnList
          .map((t) => VoiceTransaction.fromJson(
                t as Map<String, dynamic>,
              ))
          .toList(),
      isMultiIntent: json['is_multi_intent'] as bool? ?? false,
      confidenceNote: json['confidence_note'] as String?,
      bookingId: (json['booking_id'] as num?)?.toInt(),
    );
  }

  Map<String, dynamic> toJson() => {
        'raw_transcript': rawTranscript,
        'entry_timestamp': entryTimestamp,
        'transactions': transactions.map((t) => t.toJson()).toList(),
        'is_multi_intent': isMultiIntent,
        'confidence_note': confidenceNote,
        'booking_id': bookingId,
      };

  VoiceParseResult withTransactionAt(
    int index,
    VoiceTransaction updated,
  ) {
    final newList = List<VoiceTransaction>.from(transactions);
    newList[index] = updated;

    return VoiceParseResult(
      rawTranscript: rawTranscript,
      entryTimestamp: entryTimestamp,
      transactions: newList,
      isMultiIntent: isMultiIntent,
      confidenceNote: confidenceNote,
      bookingId: bookingId,
    );
  }

  VoiceParseResult withoutTransactionAt(int index) {
    final newList = List<VoiceTransaction>.from(transactions)
      ..removeAt(index);

    return VoiceParseResult(
      rawTranscript: rawTranscript,
      entryTimestamp: entryTimestamp,
      transactions: newList,
      isMultiIntent: newList.length > 1,
      confidenceNote: confidenceNote,
      bookingId: bookingId,
    );
  }
}
