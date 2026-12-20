import 'dart:async';

import 'package:collection/collection.dart';

import '/backend/schema/util/firestore_util.dart';
import '/backend/schema/util/schema_util.dart';

import 'index.dart';
import '/flutter_flow/flutter_flow_util.dart';

/// A craving, slip or daily check-in. Lives at `users/{uid}/check_ins/{id}`.
/// See docs/ml/DATA_CONTRACT.md for the meaning of each field.
class CheckInsRecord extends FirestoreRecord {
  CheckInsRecord._(
    DocumentReference reference,
    Map<String, dynamic> data,
  ) : super(reference, data) {
    _initializeFields();
  }

  // "created_at" field.
  DateTime? _createdAt;
  DateTime? get createdAt => _createdAt;
  bool hasCreatedAt() => _createdAt != null;

  // "type" field.
  String? _type;
  String get type => _type ?? '';
  bool hasType() => _type != null;

  // "intensity" field.
  int? _intensity;
  int get intensity => _intensity ?? 0;
  bool hasIntensity() => _intensity != null;

  // "mood" field.
  int? _mood;
  int get mood => _mood ?? 0;
  bool hasMood() => _mood != null;

  // "trigger" field.
  String? _trigger;
  String get trigger => _trigger ?? '';
  bool hasTrigger() => _trigger != null;

  // "trigger_source" field.
  String? _triggerSource;
  String get triggerSource => _triggerSource ?? '';
  bool hasTriggerSource() => _triggerSource != null;

  // "note" field.
  String? _note;
  String get note => _note ?? '';
  bool hasNote() => _note != null;

  // "tz_offset_min" field.
  int? _tzOffsetMin;
  int get tzOffsetMin => _tzOffsetMin ?? 0;
  bool hasTzOffsetMin() => _tzOffsetMin != null;

  DocumentReference get parentReference => reference.parent.parent!;

  void _initializeFields() {
    _createdAt = snapshotData['created_at'] as DateTime?;
    _type = snapshotData['type'] as String?;
    _intensity = castToType<int>(snapshotData['intensity']);
    _mood = castToType<int>(snapshotData['mood']);
    _trigger = snapshotData['trigger'] as String?;
    _triggerSource = snapshotData['trigger_source'] as String?;
    _note = snapshotData['note'] as String?;
    _tzOffsetMin = castToType<int>(snapshotData['tz_offset_min']);
  }

  static Query<Map<String, dynamic>> collection([DocumentReference? parent]) =>
      parent != null
          ? parent.collection('check_ins')
          : FirebaseFirestore.instance.collectionGroup('check_ins');

  static DocumentReference createDoc(DocumentReference parent, {String? id}) =>
      parent.collection('check_ins').doc(id);

  static Stream<CheckInsRecord> getDocument(DocumentReference ref) =>
      ref.snapshots().map((s) => CheckInsRecord.fromSnapshot(s));

  static Future<CheckInsRecord> getDocumentOnce(DocumentReference ref) =>
      ref.get().then((s) => CheckInsRecord.fromSnapshot(s));

  static CheckInsRecord fromSnapshot(DocumentSnapshot snapshot) =>
      CheckInsRecord._(
        snapshot.reference,
        mapFromFirestore(snapshot.data() as Map<String, dynamic>),
      );

  static CheckInsRecord getDocumentFromData(
    Map<String, dynamic> data,
    DocumentReference reference,
  ) =>
      CheckInsRecord._(reference, mapFromFirestore(data));

  @override
  String toString() =>
      'CheckInsRecord(reference: ${reference.path}, data: $snapshotData)';

  @override
  int get hashCode => reference.path.hashCode;

  @override
  bool operator ==(other) =>
      other is CheckInsRecord &&
      reference.path.hashCode == other.reference.path.hashCode;
}

Map<String, dynamic> createCheckInsRecordData({
  DateTime? createdAt,
  String? type,
  int? intensity,
  int? mood,
  String? trigger,
  String? triggerSource,
  String? note,
  int? tzOffsetMin,
}) {
  final firestoreData = mapToFirestore(
    <String, dynamic>{
      'created_at': createdAt,
      'type': type,
      'intensity': intensity,
      'mood': mood,
      'trigger': trigger,
      'trigger_source': triggerSource,
      'note': note,
      'tz_offset_min': tzOffsetMin,
    }.withoutNulls,
  );

  return firestoreData;
}

class CheckInsRecordDocumentEquality implements Equality<CheckInsRecord> {
  const CheckInsRecordDocumentEquality();

  @override
  bool equals(CheckInsRecord? e1, CheckInsRecord? e2) {
    return e1?.createdAt == e2?.createdAt &&
        e1?.type == e2?.type &&
        e1?.intensity == e2?.intensity &&
        e1?.mood == e2?.mood &&
        e1?.trigger == e2?.trigger &&
        e1?.triggerSource == e2?.triggerSource &&
        e1?.note == e2?.note &&
        e1?.tzOffsetMin == e2?.tzOffsetMin;
  }

  @override
  int hash(CheckInsRecord? e) => const ListEquality().hash([
        e?.createdAt,
        e?.type,
        e?.intensity,
        e?.mood,
        e?.trigger,
        e?.triggerSource,
        e?.note,
        e?.tzOffsetMin
      ]);

  @override
  bool isValidKey(Object? o) => o is CheckInsRecord;
}
