import 'services/web_download.dart';
import 'package:flutter/material.dart';
import 'services/api_service.dart';

const String kApiBaseUrl = 'https://compta-niger.up.railway.app';

void main() {
  runApp(const ComptaNigerApp());
}

class ComptaNigerApp extends StatelessWidget {
  const ComptaNigerApp({super.key});

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'Compta Niger (SYSCOHADA)',
      theme: ThemeData(colorSchemeSeed: Colors.teal, useMaterial3: true),
      home: LoginPage(api: ApiService(kApiBaseUrl)),
    );
  }
}

class LoginPage extends StatefulWidget {
  final ApiService api;
  const LoginPage({super.key, required this.api});

  @override
  State<LoginPage> createState() => _LoginPageState();
}

class _LoginPageState extends State<LoginPage> {
  final _emailCtrl = TextEditingController(text: 'yansambouadamou@gmail.com');
  final _passCtrl = TextEditingController();
  bool _loading = false;
  String? _error;

  Future<void> _submit() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final session = await widget.api.login(
        _emailCtrl.text.trim(),
        _passCtrl.text,
      );
      final role = (session['role'] ?? session['user']?['role'] ?? 'LECTURE').toString();
      if (!mounted) return;
      Navigator.of(context).pushReplacement(
        MaterialPageRoute(
          builder: (_) => HomeShell(api: widget.api, role: role),
        ),
      );
    } catch (e) {
      setState(() => _error = e.toString());
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Connexion — Compta Niger')),
      body: Center(
        child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 420),
          child: Padding(
            padding: const EdgeInsets.all(24),
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                TextField(
                  controller: _emailCtrl,
                  decoration: const InputDecoration(labelText: 'Email'),
                ),
                const SizedBox(height: 12),
                TextField(
                  controller: _passCtrl,
                  obscureText: true,
                  decoration: const InputDecoration(labelText: 'Mot de passe'),
                  onSubmitted: (_) => _loading ? null : _submit(),
                ),
                if (_error != null) ...[
                  const SizedBox(height: 12),
                  Text(_error!, style: const TextStyle(color: Colors.red)),
                ],
                const SizedBox(height: 20),
                SizedBox(
                  width: double.infinity,
                  child: FilledButton(
                    onPressed: _loading ? null : _submit,
                    child: Text(_loading ? 'Connexion...' : 'Se connecter'),
                  ),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

class HomeShell extends StatefulWidget {
  final ApiService api;
  final String role;
  const HomeShell({super.key, required this.api, required this.role});

  @override
  State<HomeShell> createState() => _HomeShellState();
}

class _HomeShellState extends State<HomeShell> {
  int _index = 0;

  @override
  Widget build(BuildContext context) {
    final canManageUsers = widget.role == 'ADMIN';
    final pages = <Widget>[
      EntryGridTab(api: widget.api, role: widget.role),
      BalanceTab(api: widget.api),
      if (canManageUsers) UsersTab(api: widget.api),
    ];
    final destinations = <NavigationDestination>[
      const NavigationDestination(icon: Icon(Icons.grid_on), label: 'Journal FCFA'),
      const NavigationDestination(icon: Icon(Icons.balance), label: 'Balance'),
      if (canManageUsers)
        const NavigationDestination(icon: Icon(Icons.people), label: 'Utilisateurs'),
    ];

    return Scaffold(
      appBar: AppBar(
        title: Text('Compta Niger — ${widget.role}'),
        actions: [
          IconButton(
            tooltip: 'Déconnexion',
            icon: const Icon(Icons.logout),
            onPressed: () => Navigator.of(context).pushReplacement(
              MaterialPageRoute(builder: (_) => LoginPage(api: ApiService(kApiBaseUrl))),
            ),
          ),
        ],
      ),
      body: pages[_index],
      bottomNavigationBar: destinations.length > 1
          ? NavigationBar(
              selectedIndex: _index,
              onDestinationSelected: (i) => setState(() => _index = i),
              destinations: destinations,
            )
          : null,
    );
  }
}

class EntryGridTab extends StatefulWidget {
  final ApiService api;
  final String role;
  const EntryGridTab({super.key, required this.api, required this.role});

  @override
  State<EntryGridTab> createState() => _EntryGridTabState();
}

class _EntryGridTabState extends State<EntryGridTab> {
  final _journalCtrl = TextEditingController(text: 'OD');
  final _dateCtrl = TextEditingController(text: '2026-12-22');
  final _descCtrl = TextEditingController(text: 'Écriture SYSCOHADA');
  final _debitAccount = TextEditingController(text: '6011');
  final _creditAccount = TextEditingController(text: '4011');
  final _amountXof = TextEditingController(text: '10000');
  String? _lastEntryId;
  String? _statusMsg;

  bool get _canWrite => widget.role != 'LECTURE';
  bool get _canPost => widget.role == 'ADMIN' || widget.role == 'CHEF_COMPTABLE';

  Future<void> _saveDraft() async {
    final amount = int.tryParse(_amountXof.text.trim()) ?? 0;
    if (amount <= 0) {
      setState(() => _statusMsg = 'Montant FCFA invalide.');
      return;
    }
    try {
      final res = await widget.api.createEntry(
        fiscalPeriodId: 1,
        journalCode: _journalCtrl.text.trim(),
        entryDate: _dateCtrl.text.trim(),
        description: _descCtrl.text.trim(),
        lines: [
          {
            'account_code': _debitAccount.text.trim(),
            'label': _descCtrl.text.trim(),
            'debit_xof': amount,
            'credit_xof': 0,
          },
          {
            'account_code': _creditAccount.text.trim(),
            'label': _descCtrl.text.trim(),
            'debit_xof': 0,
            'credit_xof': amount,
          },
        ],
      );
      setState(() {
        _lastEntryId = res['id']?.toString();
        _statusMsg = 'Brouillon enregistré (${_lastEntryId ?? 'OK'}).';
      });
    } catch (e) {
      setState(() => _statusMsg = e.toString());
    }
  }

  Future<void> _validateEntry() async {
    if (_lastEntryId == null) return;
    try {
      await widget.api.postEntry(_lastEntryId!);
      setState(() => _statusMsg = 'Écriture $_lastEntryId validée (POSTED).');
    } catch (e) {
      setState(() => _statusMsg = e.toString());
    }
  }

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.all(16),
      child: ListView(
        children: [
          Row(
            children: [
              Expanded(child: TextField(controller: _journalCtrl, decoration: const InputDecoration(labelText: 'Journal'))),
              const SizedBox(width: 12),
              Expanded(child: TextField(controller: _dateCtrl, decoration: const InputDecoration(labelText: 'Date (AAAA-MM-JJ)'))),
            ],
          ),
          const SizedBox(height: 12),
          TextField(controller: _descCtrl, decoration: const InputDecoration(labelText: 'Libellé')),
          const SizedBox(height: 16),
          Row(
            children: [
              Expanded(child: TextField(controller: _debitAccount, decoration: const InputDecoration(labelText: 'Compte Débit'))),
              const SizedBox(width: 12),
              Expanded(child: TextField(controller: _creditAccount, decoration: const InputDecoration(labelText: 'Compte Crédit'))),
              const SizedBox(width: 12),
              Expanded(child: TextField(controller: _amountXof, keyboardType: TextInputType.number, decoration: const InputDecoration(labelText: 'Montant (FCFA)'))),
            ],
          ),
          const SizedBox(height: 20),
          Wrap(
            spacing: 12,
            children: [
              FilledButton(
                onPressed: _canWrite ? _saveDraft : null,
                child: const Text('Enregistrer brouillon'),
              ),
              OutlinedButton(
                onPressed: (_canPost && _lastEntryId != null) ? _validateEntry : null,
                child: const Text('Valider définitivement'),
              ),
            ],
          ),
          if (_statusMsg != null) ...[
            const SizedBox(height: 16),
            Text(_statusMsg!),
          ],
        ],
      ),
    );
  }
}

class UsersTab extends StatefulWidget {
  final ApiService api;
  const UsersTab({super.key, required this.api});

  @override
  State<UsersTab> createState() => _UsersTabState();
}

class _UsersTabState extends State<UsersTab> {
  final _nameCtrl = TextEditingController();
  final _emailCtrl = TextEditingController();
  final _passCtrl = TextEditingController();
  String _role = 'SAISIE';
  String? _msg;

  Future<void> _create() async {
    try {
      await widget.api.createUser(
        fullName: _nameCtrl.text.trim(),
        email: _emailCtrl.text.trim(),
        password: _passCtrl.text,
        role: _role,
      );
      _nameCtrl.clear();
      _emailCtrl.clear();
      _passCtrl.clear();
      setState(() => _msg = 'Utilisateur créé avec le rôle $_role.');
    } catch (e) {
      setState(() => _msg = e.toString());
    }
  }

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.all(16),
      child: ListView(
        children: [
          TextField(controller: _nameCtrl, decoration: const InputDecoration(labelText: 'Nom complet')),
          const SizedBox(height: 12),
          TextField(controller: _emailCtrl, decoration: const InputDecoration(labelText: 'Email')),
          const SizedBox(height: 12),
          TextField(controller: _passCtrl, obscureText: true, decoration: const InputDecoration(labelText: 'Mot de passe')),
          const SizedBox(height: 12),
          DropdownButtonFormField<String>(
            initialValue: _role,
            items: const [
              DropdownMenuItem(value: 'SAISIE', child: Text('SAISIE')),
              DropdownMenuItem(value: 'CHEF_COMPTABLE', child: Text('CHEF_COMPTABLE')),
              DropdownMenuItem(value: 'LECTURE', child: Text('LECTURE')),
              DropdownMenuItem(value: 'ADMIN', child: Text('ADMIN')),
            ],
            onChanged: (v) => setState(() => _role = v ?? 'SAISIE'),
            decoration: const InputDecoration(labelText: 'Rôle'),
          ),
          const SizedBox(height: 16),
          FilledButton(onPressed: _create, child: const Text('Créer le compte')),
          if (_msg != null) ...[
            const SizedBox(height: 12),
            Text(_msg!),
          ],
        ],
      ),
    );
  }
}


class BalanceTab extends StatefulWidget {
  final ApiService api;
  const BalanceTab({super.key, required this.api});

  @override
  State<BalanceTab> createState() => _BalanceTabState();
}

class _BalanceTabState extends State<BalanceTab> {
  final _periodCtrl = TextEditingController(text: '1');
  final _prefixCtrl = TextEditingController();
  int? _classFilter;
  bool _loading = false;
  String? _error;
  Map<String, dynamic>? _report;

  String _fmtXof(dynamic value) {
    final n = (value is num) ? value.toInt() : int.tryParse('$value') ?? 0;
    final sign = n < 0 ? '-' : '';
    final digits = n.abs().toString();
    final buf = StringBuffer();
    for (int i = 0; i < digits.length; i++) {
      if (i > 0 && (digits.length - i) % 3 == 0) buf.write(' ');
      buf.write(digits[i]);
    }
    return '$sign${buf.toString()} FCFA';
  }

  Future<void> _load() async {
    final periodId = int.tryParse(_periodCtrl.text.trim());
    if (periodId == null || periodId < 1) {
      setState(() => _error = 'Exercice comptable invalide.');
      return;
    }
    setState(() { _loading = true; _error = null; });
    try {
      final data = await widget.api.getTrialBalance(
        fiscalPeriodId: periodId,
        classFilter: _classFilter,
        accountPrefix: _prefixCtrl.text,
      );
      setState(() => _report = data);
    } catch (e) {
      setState(() => _error = e.toString());
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  @override
  void initState() {
    super.initState();
    _load();
  }

  @override
  Widget build(BuildContext context) {
    final lines = (_report?['lines'] as List?) ?? const [];
    final isBalanced = _report?['is_balanced'] == true;
    return Padding(
      padding: const EdgeInsets.all(16),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Wrap(
            spacing: 12,
            runSpacing: 12,
            crossAxisAlignment: WrapCrossAlignment.end,
            children: [
              SizedBox(width: 140, child: TextField(controller: _periodCtrl, keyboardType: TextInputType.number, decoration: const InputDecoration(labelText: 'Exercice ID'))),
              SizedBox(
                width: 170,
                child: DropdownButtonFormField<int?>(
                  initialValue: _classFilter,
                  decoration: const InputDecoration(labelText: 'Classe SYSCOHADA'),
                  items: const [
                    DropdownMenuItem(value: null, child: Text('Toutes (1-9)')),
                    DropdownMenuItem(value: 1, child: Text('Classe 1')),
                    DropdownMenuItem(value: 2, child: Text('Classe 2')),
                    DropdownMenuItem(value: 3, child: Text('Classe 3')),
                    DropdownMenuItem(value: 4, child: Text('Classe 4')),
                    DropdownMenuItem(value: 5, child: Text('Classe 5')),
                    DropdownMenuItem(value: 6, child: Text('Classe 6')),
                    DropdownMenuItem(value: 7, child: Text('Classe 7')),
                    DropdownMenuItem(value: 8, child: Text('Classe 8')),
                  ],
                  onChanged: (v) => setState(() => _classFilter = v),
                ),
              ),
              SizedBox(width: 170, child: TextField(controller: _prefixCtrl, decoration: const InputDecoration(labelText: 'Pr?fixe compte'))),
              FilledButton.icon(onPressed: _loading ? null : _load, icon: const Icon(Icons.refresh), label: Text(_loading ? 'Chargement...' : 'Actualiser')),
              OutlinedButton.icon(
                onPressed: _loading ? null : _exportCsv,
                icon: const Icon(Icons.download),
                label: const Text('Export CSV'),
              ),
            ],
          ),
          const SizedBox(height: 12),
          if (_report != null)
            Card(
              child: Padding(
                padding: const EdgeInsets.all(12),
                child: Wrap(
                  spacing: 24,
                  runSpacing: 8,
                  children: [
                    Text('D?bit : ${_fmtXof(_report!['total_debit_xof'])}'),
                    Text('Cr?dit : ${_fmtXof(_report!['total_credit_xof'])}'),
                    Text('Solde D?biteur : ${_fmtXof(_report!['total_balance_debit_xof'])}'),
                    Text('Solde Cr?diteur : ${_fmtXof(_report!['total_balance_credit_xof'])}'),
                    Text(isBalanced ? '?quilibre : OK' : '?quilibre : ?CART', style: TextStyle(fontWeight: FontWeight.bold, color: isBalanced ? Colors.green : Colors.red)),
                  ],
                ),
              ),
            ),
          if (_error != null) Text(_error!, style: const TextStyle(color: Colors.red)),
          const SizedBox(height: 12),
          Expanded(
            child: SingleChildScrollView(
              scrollDirection: Axis.horizontal,
              child: DataTable(
                columns: const [
                  DataColumn(label: Text('Compte')),
                  DataColumn(label: Text('Libell?')),
                  DataColumn(label: Text('D?bit (FCFA)'), numeric: true),
                  DataColumn(label: Text('Cr?dit (FCFA)'), numeric: true),
                  DataColumn(label: Text('Solde D?biteur'), numeric: true),
                  DataColumn(label: Text('Solde Cr?diteur'), numeric: true),
                ],
                rows: lines.map((raw) {
                  final row = raw as Map<String, dynamic>;
                  return DataRow(cells: [
                    DataCell(Text('${row['account_code']}')),
                    DataCell(Text('${row['account_label']}')),
                    DataCell(Text(_fmtXof(row['total_debit_xof']))),
                    DataCell(Text(_fmtXof(row['total_credit_xof']))),
                    DataCell(Text(_fmtXof(row['balance_debit_xof']))),
                    DataCell(Text(_fmtXof(row['balance_credit_xof']))),
                  ]);
                }).toList(),
              ),
            ),
          ),
        ],
      ),
    );
  }
  Future<void> _exportCsv() async {
    final periodId = int.tryParse(_periodCtrl.text.trim()) ?? 1;
    try {
      final bytes = await widget.api.downloadTrialBalanceCsv(
        fiscalPeriodId: periodId,
        classFilter: _classFilter,
        accountPrefix: _prefixCtrl.text,
      );
      await saveBytesAsFile(bytes, 'balance_syscohada_ex_$periodId.csv');
    } catch (e) {
      if (mounted) setState(() => _error = e.toString());
    }
  }
}
