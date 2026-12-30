import 'dart:convert';
import 'package:http/http.dart' as http;

class ApiService {
  final String baseUrl;
  String? _token;

  ApiService(this.baseUrl);

  String? get token => _token;

  Future<Map<String, dynamic>> login(String email, String password) async {
    final res = await http.post(
      Uri.parse('$baseUrl/auth/login'),
      headers: {'Content-Type': 'application/json'},
      body: jsonEncode({'email': email, 'password': password}),
    );
    if (res.statusCode != 200) {
      throw Exception('Connexion ?chou?e (${res.statusCode}): ${res.body}');
    }
    final data = jsonDecode(res.body) as Map<String, dynamic>;
    _token = data['access_token'] as String?;
    return data;
  }

  Future<void> createUser({
    required String fullName,
    required String email,
    required String password,
    required String role,
  }) async {
    final res = await http.post(
      Uri.parse('$baseUrl/users'),
      headers: {
        'Content-Type': 'application/json',
        'Authorization': 'Bearer $_token',
      },
      body: jsonEncode({
        'full_name': fullName,
        'email': email,
        'password': password,
        'role': role,
      }),
    );
    if (res.statusCode != 200 && res.statusCode != 201) {
      throw Exception('Cr?ation utilisateur impossible: ${res.body}');
    }
  }

  Future<Map<String, dynamic>> createEntry({
    required int fiscalPeriodId,
    required String journalCode,
    required String entryDate,
    String? reference,
    required String description,
    required List<Map<String, dynamic>> lines,
  }) async {
    final res = await http.post(
      Uri.parse('$baseUrl/entries'),
      headers: {
        'Content-Type': 'application/json',
        'Authorization': 'Bearer $_token',
      },
      body: jsonEncode({
        'fiscal_period_id': fiscalPeriodId,
        'journal_code': journalCode,
        'entry_date': entryDate,
        'reference': reference,
        'description': description,
        'lines': lines,
      }),
    );
    if (res.statusCode != 200 && res.statusCode != 201) {
      throw Exception('Enregistrement brouillon impossible: ${res.body}');
    }
    return jsonDecode(res.body) as Map<String, dynamic>;
  }

  Future<Map<String, dynamic>> postEntry(String entryId) async {
    final res = await http.post(
      Uri.parse('$baseUrl/entries/$entryId/post'),
      headers: {'Authorization': 'Bearer $_token'},
    );
    if (res.statusCode != 200) {
      throw Exception('Validation impossible: ${res.body}');
    }
    return jsonDecode(res.body) as Map<String, dynamic>;
  }

  Future<Map<String, dynamic>> getTrialBalance({
    required int fiscalPeriodId,
    int? classFilter,
    String? accountPrefix,
  }) async {
    final query = <String, String>{
      'fiscal_period_id': fiscalPeriodId.toString(),
      if (classFilter != null) 'class_filter': classFilter.toString(),
      if (accountPrefix != null && accountPrefix.trim().isNotEmpty)
        'account_prefix': accountPrefix.trim(),
    };
    final uri = Uri.parse('$baseUrl/reports/trial-balance').replace(queryParameters: query);
    final res = await http.get(uri, headers: {'Authorization': 'Bearer $_token'});
    if (res.statusCode != 200) {
      throw Exception('Chargement balance impossible (${res.statusCode}): ${res.body}');
    }
    return jsonDecode(res.body) as Map<String, dynamic>;
  }

  Future<List<int>> downloadTrialBalanceCsv({
    required int fiscalPeriodId,
    int? classFilter,
    String? accountPrefix,
  }) async {
    final query = <String, String>{
      'fiscal_period_id': fiscalPeriodId.toString(),
      if (classFilter != null) 'class_filter': classFilter.toString(),
      if (accountPrefix != null && accountPrefix.trim().isNotEmpty)
        'account_prefix': accountPrefix.trim(),
    };
    final uri = Uri.parse('$baseUrl/reports/trial-balance.csv').replace(queryParameters: query);
    final res = await http.get(uri, headers: {'Authorization': 'Bearer $_token'});
    if (res.statusCode != 200) {
      throw Exception('Export CSV balance impossible (${res.statusCode}): ${res.body}');
    }
    return res.bodyBytes;
  }

  Future<List<int>> downloadLedgerCsv({
    required int fiscalPeriodId,
    required String accountCode,
    String? dateFrom,
    String? dateTo,
  }) async {
    final query = <String, String>{
      'fiscal_period_id': fiscalPeriodId.toString(),
      'account_code': accountCode.trim(),
      if (dateFrom != null && dateFrom.trim().isNotEmpty) 'date_from': dateFrom.trim(),
      if (dateTo != null && dateTo.trim().isNotEmpty) 'date_to': dateTo.trim(),
    };
    final uri = Uri.parse('$baseUrl/reports/ledger.csv').replace(queryParameters: query);
    final res = await http.get(uri, headers: {'Authorization': 'Bearer $_token'});
    if (res.statusCode != 200) {
      throw Exception('Export CSV grand livre impossible (${res.statusCode}): ${res.body}');
    }
    return res.bodyBytes;
  }
}
