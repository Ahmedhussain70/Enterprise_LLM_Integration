using API_System.Data;
using Microsoft.AspNetCore.Mvc;
using Microsoft.EntityFrameworkCore;

namespace API_System.Controllers
{
    [ApiController]
    [Route("api/accounting")]
    public class AccountingController : ControllerBase
    {
        private readonly ApplicationDbContext _context;

        public AccountingController(ApplicationDbContext context)
        {
            _context = context;
        }

        private static DateTime? NormalizeToDate(DateTime? to) =>
            to.HasValue
                ? (to.Value.TimeOfDay == TimeSpan.Zero ? to.Value.Date.AddDays(1) : to.Value.AddTicks(1))
                : null;

        [HttpGet("overview")]
        public async Task<IActionResult> GetOverview([FromQuery] DateTime? from, [FromQuery] DateTime? to)
        {
            var toExclusive = NormalizeToDate(to);

            var periodLines = _context.JournalEntryLines
                .AsNoTracking()
                .Where(l => l.JournalEntry.IsPosted);

            if (from.HasValue)
                periodLines = periodLines.Where(l => l.JournalEntry.EntryDate >= from.Value);
            if (toExclusive.HasValue)
                periodLines = periodLines.Where(l => l.JournalEntry.EntryDate < toExclusive.Value);

            var periodByAccount = await periodLines
                .GroupBy(l => new { l.Account.AccountCode, l.Account.AccountType })
                .Select(g => new
                {
                    g.Key.AccountCode,
                    g.Key.AccountType,
                    Debit = g.Sum(x => x.DebitAmount),
                    Credit = g.Sum(x => x.CreditAmount)
                })
                .ToListAsync();

            var grossRevenue = periodByAccount
                .Where(x => x.AccountCode == "4010")
                .Sum(x => x.Credit - x.Debit);
            var salesReturns = periodByAccount
                .Where(x => x.AccountCode == "4020")
                .Sum(x => x.Debit - x.Credit);
            var netRevenue = grossRevenue - salesReturns;
            var cogs = periodByAccount
                .Where(x => x.AccountCode == "5010")
                .Sum(x => x.Debit - x.Credit);
            var operatingExpenses = periodByAccount
                .Where(x => x.AccountType == "Expense" && x.AccountCode != "5010")
                .Sum(x => x.Debit - x.Credit);
            var grossProfit = netRevenue - cogs;
            var netProfit = grossProfit - operatingExpenses;

            // Current Asset & Liability balances (as of `to` or latest)
            var balanceLines = _context.JournalEntryLines
                .AsNoTracking()
                .Where(l => l.JournalEntry.IsPosted);
            if (toExclusive.HasValue)
                balanceLines = balanceLines.Where(l => l.JournalEntry.EntryDate < toExclusive.Value);

            var keyBalances = await balanceLines
                .Where(l => l.Account.AccountCode == "1010" ||
                            l.Account.AccountCode == "1020" ||
                            l.Account.AccountCode == "1100" ||
                            l.Account.AccountCode == "1200" ||
                            l.Account.AccountCode == "2010")
                .GroupBy(l => l.Account.AccountCode)
                .Select(g => new
                {
                    AccountCode = g.Key,
                    Debit = g.Sum(x => x.DebitAmount),
                    Credit = g.Sum(x => x.CreditAmount)
                })
                .ToListAsync();

            decimal GetBal(string code, bool creditNormal = false)
            {
                var row = keyBalances.FirstOrDefault(x => x.AccountCode == code);
                if (row == null) return 0m;
                return creditNormal ? row.Credit - row.Debit : row.Debit - row.Credit;
            }

            var paymentsQuery = _context.Payments.AsNoTracking();
            if (from.HasValue)
                paymentsQuery = paymentsQuery.Where(p => p.PaymentDate >= from.Value);
            if (toExclusive.HasValue)
                paymentsQuery = paymentsQuery.Where(p => p.PaymentDate < toExclusive.Value);

            var paymentTotals = await paymentsQuery
                .GroupBy(p => p.PaymentType)
                .Select(g => new { PaymentType = g.Key, Total = g.Sum(x => x.Amount), Count = g.Count() })
                .ToListAsync();

            var jeCountQuery = _context.JournalEntries.AsNoTracking().Where(j => j.IsPosted);
            if (from.HasValue)
                jeCountQuery = jeCountQuery.Where(j => j.EntryDate >= from.Value);
            if (toExclusive.HasValue)
                jeCountQuery = jeCountQuery.Where(j => j.EntryDate < toExclusive.Value);

            return Ok(new
            {
                Company = "Alpha Trading Company",
                Currency = "EGP",
                Period = new { From = from, To = to },
                ProfitAndLoss = new
                {
                    GrossSalesRevenue = grossRevenue,
                    SalesReturns = salesReturns,
                    NetRevenue = netRevenue,
                    CostOfGoodsSold = cogs,
                    GrossProfit = grossProfit,
                    OperatingExpenses = operatingExpenses,
                    NetProfit = netProfit
                },
                Balances = new
                {
                    CashOnHand = GetBal("1010"),
                    BankBalance = GetBal("1020"),
                    TotalCashAndBank = GetBal("1010") + GetBal("1020"),
                    AccountsReceivable = GetBal("1100"),
                    InventoryAsset = GetBal("1200"),
                    AccountsPayable = GetBal("2010", creditNormal: true)
                },
                CashFlowInPeriod = new
                {
                    CustomerReceipts = paymentTotals.FirstOrDefault(x => x.PaymentType == "CustomerReceipt")?.Total ?? 0m,
                    SupplierPayments = paymentTotals.FirstOrDefault(x => x.PaymentType == "SupplierPayment")?.Total ?? 0m
                },
                PostedJournalEntriesCount = await jeCountQuery.CountAsync()
            });
        }

        [HttpGet("accounts")]
        public async Task<IActionResult> GetAccounts(
            [FromQuery] string? type,
            [FromQuery] bool? isActive,
            [FromQuery] string? search)
        {
            var query = _context.Accounts.AsNoTracking();

            if (!string.IsNullOrWhiteSpace(type))
                query = query.Where(a => a.AccountType == type);
            if (isActive.HasValue)
                query = query.Where(a => a.IsActive == isActive.Value);
            if (!string.IsNullOrWhiteSpace(search))
                query = query.Where(a => a.AccountCode.Contains(search) || a.AccountName.Contains(search));

            var accounts = await query
                .OrderBy(a => a.AccountCode)
                .Select(a => new
                {
                    a.Id,
                    a.AccountCode,
                    a.AccountName,
                    a.AccountType,
                    a.NormalBalance,
                    a.Description,
                    a.IsActive,
                    TotalDebit = a.JournalEntryLines
                        .Where(l => l.JournalEntry.IsPosted)
                        .Sum(l => (decimal?)l.DebitAmount) ?? 0m,
                    TotalCredit = a.JournalEntryLines
                        .Where(l => l.JournalEntry.IsPosted)
                        .Sum(l => (decimal?)l.CreditAmount) ?? 0m
                })
                .ToListAsync();

            var result = accounts.Select(a => new
            {
                a.Id,
                a.AccountCode,
                a.AccountName,
                a.AccountType,
                a.NormalBalance,
                a.Description,
                a.IsActive,
                a.TotalDebit,
                a.TotalCredit,
                Balance = a.NormalBalance == "Debit" ? a.TotalDebit - a.TotalCredit : a.TotalCredit - a.TotalDebit,
                Currency = "EGP"
            });

            return Ok(result);
        }

        [HttpGet("accounts/{id:int}")]
        public async Task<IActionResult> GetAccountById(int id, [FromQuery] DateTime? from, [FromQuery] DateTime? to)
        {
            var account = await _context.Accounts
                .AsNoTracking()
                .Where(a => a.Id == id)
                .Select(a => new
                {
                    a.Id,
                    a.AccountCode,
                    a.AccountName,
                    a.AccountType,
                    a.NormalBalance,
                    a.Description,
                    a.IsActive
                })
                .FirstOrDefaultAsync();

            if (account == null)
                return NotFound(new { Message = $"Account {id} not found." });

            var toExclusive = NormalizeToDate(to);
            var linesQuery = _context.JournalEntryLines
                .AsNoTracking()
                .Where(l => l.AccountId == id && l.JournalEntry.IsPosted);

            if (from.HasValue)
                linesQuery = linesQuery.Where(l => l.JournalEntry.EntryDate >= from.Value);
            if (toExclusive.HasValue)
                linesQuery = linesQuery.Where(l => l.JournalEntry.EntryDate < toExclusive.Value);

            var totals = await linesQuery
                .GroupBy(l => 1)
                .Select(g => new
                {
                    TotalDebit = g.Sum(x => x.DebitAmount),
                    TotalCredit = g.Sum(x => x.CreditAmount),
                    TransactionCount = g.Count()
                })
                .FirstOrDefaultAsync();

            var recentLines = await linesQuery
                .OrderByDescending(l => l.JournalEntry.EntryDate)
                .ThenByDescending(l => l.Id)
                .Take(50)
                .Select(l => new
                {
                    l.Id,
                    l.JournalEntryId,
                    l.JournalEntry.EntryNumber,
                    l.JournalEntry.EntryDate,
                    l.JournalEntry.ReferenceType,
                    l.DebitAmount,
                    l.CreditAmount,
                    Description = l.Description ?? l.JournalEntry.Description
                })
                .ToListAsync();

            var totalDebit = totals?.TotalDebit ?? 0m;
            var totalCredit = totals?.TotalCredit ?? 0m;
            var balance = account.NormalBalance == "Debit" ? totalDebit - totalCredit : totalCredit - totalDebit;

            return Ok(new
            {
                Account = account,
                Currency = "EGP",
                Period = new { From = from, To = to },
                TotalDebit = totalDebit,
                TotalCredit = totalCredit,
                Balance = balance,
                TransactionCount = totals?.TransactionCount ?? 0,
                RecentTransactions = recentLines
            });
        }

        [HttpGet("journal-entries")]
        public async Task<IActionResult> GetJournalEntries(
            [FromQuery] DateTime? from,
            [FromQuery] DateTime? to,
            [FromQuery] string? referenceType,
            [FromQuery] int page = 1,
            [FromQuery] int pageSize = 20)
        {
            page = Math.Max(1, page);
            pageSize = Math.Clamp(pageSize, 1, 100);
            var toExclusive = NormalizeToDate(to);

            var query = _context.JournalEntries.AsNoTracking();

            if (from.HasValue)
                query = query.Where(j => j.EntryDate >= from.Value);
            if (toExclusive.HasValue)
                query = query.Where(j => j.EntryDate < toExclusive.Value);
            if (!string.IsNullOrWhiteSpace(referenceType))
                query = query.Where(j => j.ReferenceType == referenceType);

            var totalCount = await query.CountAsync();

            var items = await query
                .OrderByDescending(j => j.EntryDate)
                .ThenByDescending(j => j.Id)
                .Skip((page - 1) * pageSize)
                .Take(pageSize)
                .Select(j => new
                {
                    j.Id,
                    j.EntryNumber,
                    j.EntryDate,
                    j.Description,
                    j.ReferenceType,
                    j.ReferenceId,
                    j.IsPosted,
                    j.Currency,
                    TotalDebit = j.Lines.Sum(l => l.DebitAmount),
                    TotalCredit = j.Lines.Sum(l => l.CreditAmount),
                    LinesCount = j.Lines.Count
                })
                .ToListAsync();

            return Ok(new
            {
                TotalCount = totalCount,
                Page = page,
                PageSize = pageSize,
                TotalPages = (int)Math.Ceiling(totalCount / (double)pageSize),
                Items = items
            });
        }

        [HttpGet("journal-entries/{id:int}")]
        public async Task<IActionResult> GetJournalEntryById(int id)
        {
            var entry = await _context.JournalEntries
                .AsNoTracking()
                .Where(j => j.Id == id)
                .Select(j => new
                {
                    j.Id,
                    j.EntryNumber,
                    j.EntryDate,
                    j.Description,
                    j.ReferenceType,
                    j.ReferenceId,
                    j.IsPosted,
                    j.Currency,
                    j.CreatedAt,
                    TotalDebit = j.Lines.Sum(l => l.DebitAmount),
                    TotalCredit = j.Lines.Sum(l => l.CreditAmount),
                    Lines = j.Lines
                        .OrderBy(l => l.Id)
                        .Select(l => new
                        {
                            l.Id,
                            l.AccountId,
                            l.Account.AccountCode,
                            l.Account.AccountName,
                            l.Account.AccountType,
                            l.DebitAmount,
                            l.CreditAmount,
                            l.Description
                        })
                        .ToList()
                })
                .FirstOrDefaultAsync();

            if (entry == null)
                return NotFound(new { Message = $"Journal entry {id} not found." });

            return Ok(entry);
        }

        [HttpGet("general-ledger")]
        public async Task<IActionResult> GetGeneralLedger(
            [FromQuery] int? accountId,
            [FromQuery] DateTime? from,
            [FromQuery] DateTime? to,
            [FromQuery] int page = 1,
            [FromQuery] int pageSize = 50)
        {
            page = Math.Max(1, page);
            pageSize = Math.Clamp(pageSize, 1, 100);
            var toExclusive = NormalizeToDate(to);

            var query = _context.JournalEntryLines
                .AsNoTracking()
                .Where(l => l.JournalEntry.IsPosted);

            if (accountId.HasValue)
                query = query.Where(l => l.AccountId == accountId.Value);
            if (from.HasValue)
                query = query.Where(l => l.JournalEntry.EntryDate >= from.Value);
            if (toExclusive.HasValue)
                query = query.Where(l => l.JournalEntry.EntryDate < toExclusive.Value);

            var summary = await query
                .GroupBy(l => 1)
                .Select(g => new
                {
                    TotalCount = g.Count(),
                    TotalDebit = g.Sum(x => x.DebitAmount),
                    TotalCredit = g.Sum(x => x.CreditAmount)
                })
                .FirstOrDefaultAsync();

            var totalCount = summary?.TotalCount ?? 0;

            var items = await query
                .OrderByDescending(l => l.JournalEntry.EntryDate)
                .ThenByDescending(l => l.Id)
                .Skip((page - 1) * pageSize)
                .Take(pageSize)
                .Select(l => new
                {
                    l.Id,
                    l.JournalEntryId,
                    l.JournalEntry.EntryNumber,
                    l.JournalEntry.EntryDate,
                    l.JournalEntry.ReferenceType,
                    l.JournalEntry.ReferenceId,
                    l.AccountId,
                    l.Account.AccountCode,
                    l.Account.AccountName,
                    l.Account.AccountType,
                    l.DebitAmount,
                    l.CreditAmount,
                    Description = l.Description ?? l.JournalEntry.Description,
                    l.JournalEntry.Currency
                })
                .ToListAsync();

            return Ok(new
            {
                Currency = "EGP",
                Period = new { From = from, To = to },
                TotalCount = totalCount,
                TotalDebit = summary?.TotalDebit ?? 0m,
                TotalCredit = summary?.TotalCredit ?? 0m,
                Page = page,
                PageSize = pageSize,
                TotalPages = (int)Math.Ceiling(totalCount / (double)pageSize),
                Items = items
            });
        }

        [HttpGet("trial-balance")]
        public async Task<IActionResult> GetTrialBalance([FromQuery] DateTime? from, [FromQuery] DateTime? to)
        {
            var toExclusive = NormalizeToDate(to);

            var linesQuery = _context.JournalEntryLines
                .AsNoTracking()
                .Where(l => l.JournalEntry.IsPosted);

            if (from.HasValue)
                linesQuery = linesQuery.Where(l => l.JournalEntry.EntryDate >= from.Value);
            if (toExclusive.HasValue)
                linesQuery = linesQuery.Where(l => l.JournalEntry.EntryDate < toExclusive.Value);

            var aggregated = await linesQuery
                .GroupBy(l => new
                {
                    l.AccountId,
                    l.Account.AccountCode,
                    l.Account.AccountName,
                    l.Account.AccountType,
                    l.Account.NormalBalance
                })
                .Select(g => new
                {
                    g.Key.AccountId,
                    g.Key.AccountCode,
                    g.Key.AccountName,
                    g.Key.AccountType,
                    g.Key.NormalBalance,
                    TotalDebit = g.Sum(x => x.DebitAmount),
                    TotalCredit = g.Sum(x => x.CreditAmount)
                })
                .OrderBy(x => x.AccountCode)
                .ToListAsync();

            var rows = aggregated.Select(x =>
            {
                var net = x.TotalDebit - x.TotalCredit;
                return new
                {
                    x.AccountId,
                    x.AccountCode,
                    x.AccountName,
                    x.AccountType,
                    x.TotalDebit,
                    x.TotalCredit,
                    DebitBalance = net > 0 ? net : 0m,
                    CreditBalance = net < 0 ? -net : 0m
                };
            }).ToList();

            var sumDebits = rows.Sum(r => r.TotalDebit);
            var sumCredits = rows.Sum(r => r.TotalCredit);
            var sumDebitBalances = rows.Sum(r => r.DebitBalance);
            var sumCreditBalances = rows.Sum(r => r.CreditBalance);

            return Ok(new
            {
                Currency = "EGP",
                Period = new { From = from, To = to },
                TotalDebits = sumDebits,
                TotalCredits = sumCredits,
                TotalDebitBalances = sumDebitBalances,
                TotalCreditBalances = sumCreditBalances,
                IsBalanced = sumDebits == sumCredits && sumDebitBalances == sumCreditBalances,
                Accounts = rows
            });
        }

        [HttpGet("income-statement")]
        public async Task<IActionResult> GetIncomeStatement([FromQuery] DateTime? from, [FromQuery] DateTime? to)
        {
            var toExclusive = NormalizeToDate(to);

            var query = _context.JournalEntryLines
                .AsNoTracking()
                .Where(l => l.JournalEntry.IsPosted &&
                           (l.Account.AccountType == "Revenue" || l.Account.AccountType == "Expense"));

            if (from.HasValue)
                query = query.Where(l => l.JournalEntry.EntryDate >= from.Value);
            if (toExclusive.HasValue)
                query = query.Where(l => l.JournalEntry.EntryDate < toExclusive.Value);

            var rows = await query
                .GroupBy(l => new
                {
                    l.Account.AccountCode,
                    l.Account.AccountName,
                    l.Account.AccountType
                })
                .Select(g => new
                {
                    g.Key.AccountCode,
                    g.Key.AccountName,
                    g.Key.AccountType,
                    Debit = g.Sum(x => x.DebitAmount),
                    Credit = g.Sum(x => x.CreditAmount)
                })
                .OrderBy(x => x.AccountCode)
                .ToListAsync();

            var revenueItems = rows
                .Where(r => r.AccountType == "Revenue")
                .Select(r => new
                {
                    r.AccountCode,
                    r.AccountName,
                    Amount = r.Credit - r.Debit
                })
                .ToList();

            var cogsItems = rows
                .Where(r => r.AccountCode == "5010")
                .Select(r => new
                {
                    r.AccountCode,
                    r.AccountName,
                    Amount = r.Debit - r.Credit
                })
                .ToList();

            var opexItems = rows
                .Where(r => r.AccountType == "Expense" && r.AccountCode != "5010")
                .Select(r => new
                {
                    r.AccountCode,
                    r.AccountName,
                    Amount = r.Debit - r.Credit
                })
                .ToList();

            var netRevenue = revenueItems.Sum(x => x.Amount);
            var totalCogs = cogsItems.Sum(x => x.Amount);
            var grossProfit = netRevenue - totalCogs;
            var totalOpex = opexItems.Sum(x => x.Amount);
            var netProfit = grossProfit - totalOpex;

            return Ok(new
            {
                Company = "Alpha Trading Company",
                Currency = "EGP",
                Period = new { From = from, To = to },
                Revenue = new
                {
                    Accounts = revenueItems,
                    NetRevenue = netRevenue
                },
                CostOfGoodsSold = new
                {
                    Accounts = cogsItems,
                    TotalCOGS = totalCogs
                },
                GrossProfit = grossProfit,
                GrossMarginPercent = netRevenue != 0 ? Math.Round(grossProfit / netRevenue * 100m, 2) : 0m,
                OperatingExpenses = new
                {
                    Accounts = opexItems,
                    TotalOperatingExpenses = totalOpex
                },
                NetProfit = netProfit,
                NetMarginPercent = netRevenue != 0 ? Math.Round(netProfit / netRevenue * 100m, 2) : 0m
            });
        }

        [HttpGet("balance-sheet")]
        public async Task<IActionResult> GetBalanceSheet([FromQuery] DateTime? asOf)
        {
            var asOfExclusive = NormalizeToDate(asOf);

            var query = _context.JournalEntryLines
                .AsNoTracking()
                .Where(l => l.JournalEntry.IsPosted);

            if (asOfExclusive.HasValue)
                query = query.Where(l => l.JournalEntry.EntryDate < asOfExclusive.Value);

            var rows = await query
                .GroupBy(l => new
                {
                    l.Account.AccountCode,
                    l.Account.AccountName,
                    l.Account.AccountType,
                    l.Account.NormalBalance
                })
                .Select(g => new
                {
                    g.Key.AccountCode,
                    g.Key.AccountName,
                    g.Key.AccountType,
                    g.Key.NormalBalance,
                    Debit = g.Sum(x => x.DebitAmount),
                    Credit = g.Sum(x => x.CreditAmount)
                })
                .OrderBy(x => x.AccountCode)
                .ToListAsync();

            var assets = rows
                .Where(r => r.AccountType == "Asset")
                .Select(r => new { r.AccountCode, r.AccountName, Balance = r.Debit - r.Credit })
                .ToList();

            var liabilities = rows
                .Where(r => r.AccountType == "Liability")
                .Select(r => new { r.AccountCode, r.AccountName, Balance = r.Credit - r.Debit })
                .ToList();

            var equity = rows
                .Where(r => r.AccountType == "Equity")
                .Select(r => new { r.AccountCode, r.AccountName, Balance = r.Credit - r.Debit })
                .ToList();

            var totalRevenue = rows.Where(r => r.AccountType == "Revenue").Sum(r => r.Credit - r.Debit);
            var totalExpenses = rows.Where(r => r.AccountType == "Expense").Sum(r => r.Debit - r.Credit);
            var currentNetIncome = totalRevenue - totalExpenses;

            var totalAssets = assets.Sum(a => a.Balance);
            var totalLiabilities = liabilities.Sum(l => l.Balance);
            var totalEquity = equity.Sum(e => e.Balance) + currentNetIncome;

            return Ok(new
            {
                Company = "Alpha Trading Company",
                Currency = "EGP",
                AsOf = asOf,
                Assets = new
                {
                    Accounts = assets,
                    TotalAssets = totalAssets
                },
                Liabilities = new
                {
                    Accounts = liabilities,
                    TotalLiabilities = totalLiabilities
                },
                Equity = new
                {
                    Accounts = equity,
                    CurrentPeriodNetIncome = currentNetIncome,
                    TotalEquity = totalEquity
                },
                TotalLiabilitiesAndEquity = totalLiabilities + totalEquity,
                IsBalanced = totalAssets == (totalLiabilities + totalEquity)
            });
        }

        [HttpGet("receivables")]
        public async Task<IActionResult> GetReceivables(
            [FromQuery] bool onlyWithBalance = true,
            [FromQuery] string? search = null,
            [FromQuery] int page = 1,
            [FromQuery] int pageSize = 20)
        {
            page = Math.Max(1, page);
            pageSize = Math.Clamp(pageSize, 1, 100);

            var query = _context.Customers.AsNoTracking();
            if (onlyWithBalance)
                query = query.Where(c => c.CurrentBalance > 0);
            if (!string.IsNullOrWhiteSpace(search))
                query = query.Where(c => c.Name.Contains(search) || c.Code.Contains(search) || c.City.Contains(search));

            var totalReceivableAllCustomers = await _context.Customers
                .AsNoTracking()
                .SumAsync(c => (decimal?)c.CurrentBalance) ?? 0m;

            var totalCount = await query.CountAsync();

            var items = await query
                .OrderByDescending(c => c.CurrentBalance)
                .ThenBy(c => c.Name)
                .Skip((page - 1) * pageSize)
                .Take(pageSize)
                .Select(c => new
                {
                    c.Id,
                    c.Code,
                    c.Name,
                    c.City,
                    c.Phone,
                    c.CreditLimit,
                    c.CurrentBalance,
                    c.Currency,
                    TotalSalesValue = c.SalesOrders
                        .Where(o => o.Status != "Cancelled")
                        .Sum(o => (decimal?)o.TotalAmount) ?? 0m,
                    UnpaidOrdersCount = c.SalesOrders
                        .Count(o => o.Status != "Cancelled" && o.TotalAmount > o.PaidAmount)
                })
                .ToListAsync();

            return Ok(new
            {
                Currency = "EGP",
                TotalAccountsReceivable = totalReceivableAllCustomers,
                TotalCount = totalCount,
                Page = page,
                PageSize = pageSize,
                TotalPages = (int)Math.Ceiling(totalCount / (double)pageSize),
                Items = items
            });
        }

        [HttpGet("payables")]
        public async Task<IActionResult> GetPayables(
            [FromQuery] bool onlyWithBalance = true,
            [FromQuery] string? search = null,
            [FromQuery] int page = 1,
            [FromQuery] int pageSize = 20)
        {
            page = Math.Max(1, page);
            pageSize = Math.Clamp(pageSize, 1, 100);

            var query = _context.Suppliers.AsNoTracking();
            if (onlyWithBalance)
                query = query.Where(s => s.CurrentBalance > 0);
            if (!string.IsNullOrWhiteSpace(search))
                query = query.Where(s => s.Name.Contains(search) || s.Code.Contains(search) || s.City.Contains(search));

            var totalPayableAllSuppliers = await _context.Suppliers
                .AsNoTracking()
                .SumAsync(s => (decimal?)s.CurrentBalance) ?? 0m;

            var totalCount = await query.CountAsync();

            var items = await query
                .OrderByDescending(s => s.CurrentBalance)
                .ThenBy(s => s.Name)
                .Skip((page - 1) * pageSize)
                .Take(pageSize)
                .Select(s => new
                {
                    s.Id,
                    s.Code,
                    s.Name,
                    s.City,
                    s.Phone,
                    s.CurrentBalance,
                    s.Currency,
                    TotalPurchasesValue = s.PurchaseOrders
                        .Where(o => o.Status == "Received")
                        .Sum(o => (decimal?)o.TotalAmount) ?? 0m,
                    UnpaidOrdersCount = s.PurchaseOrders
                        .Count(o => o.Status == "Received" && o.TotalAmount > o.PaidAmount)
                })
                .ToListAsync();

            return Ok(new
            {
                Currency = "EGP",
                TotalAccountsPayable = totalPayableAllSuppliers,
                TotalCount = totalCount,
                Page = page,
                PageSize = pageSize,
                TotalPages = (int)Math.Ceiling(totalCount / (double)pageSize),
                Items = items
            });
        }

        [HttpGet("payments")]
        public async Task<IActionResult> GetPayments(
            [FromQuery] DateTime? from,
            [FromQuery] DateTime? to,
            [FromQuery] string? paymentType,
            [FromQuery] string? method,
            [FromQuery] int page = 1,
            [FromQuery] int pageSize = 20)
        {
            page = Math.Max(1, page);
            pageSize = Math.Clamp(pageSize, 1, 100);
            var toExclusive = NormalizeToDate(to);

            var query = _context.Payments.AsNoTracking();

            if (from.HasValue)
                query = query.Where(p => p.PaymentDate >= from.Value);
            if (toExclusive.HasValue)
                query = query.Where(p => p.PaymentDate < toExclusive.Value);
            if (!string.IsNullOrWhiteSpace(paymentType))
                query = query.Where(p => p.PaymentType == paymentType);
            if (!string.IsNullOrWhiteSpace(method))
                query = query.Where(p => p.PaymentMethod == method);

            var summary = await query
                .GroupBy(p => p.PaymentType)
                .Select(g => new
                {
                    PaymentType = g.Key,
                    Count = g.Count(),
                    TotalAmount = g.Sum(x => x.Amount)
                })
                .ToListAsync();

            var totalCount = summary.Sum(s => s.Count);

            var items = await query
                .OrderByDescending(p => p.PaymentDate)
                .ThenByDescending(p => p.Id)
                .Skip((page - 1) * pageSize)
                .Take(pageSize)
                .Select(p => new
                {
                    p.Id,
                    p.PaymentNumber,
                    p.PaymentType,
                    p.PaymentDate,
                    p.Amount,
                    p.PaymentMethod,
                    p.ReferenceNumber,
                    p.Currency,
                    CustomerName = p.Customer != null ? p.Customer.Name : null,
                    SupplierName = p.Supplier != null ? p.Supplier.Name : null,
                    SalesOrderNumber = p.SalesOrder != null ? p.SalesOrder.OrderNumber : null,
                    PurchaseOrderNumber = p.PurchaseOrder != null ? p.PurchaseOrder.OrderNumber : null,
                    p.Notes
                })
                .ToListAsync();

            return Ok(new
            {
                Currency = "EGP",
                Period = new { From = from, To = to },
                SummaryByType = summary,
                TotalCount = totalCount,
                Page = page,
                PageSize = pageSize,
                TotalPages = (int)Math.Ceiling(totalCount / (double)pageSize),
                Items = items
            });
        }

        [HttpGet("sales-summary")]
        public async Task<IActionResult> GetSalesSummary([FromQuery] DateTime? from, [FromQuery] DateTime? to)
        {
            var toExclusive = NormalizeToDate(to);

            var ordersQuery = _context.SalesOrders
                .AsNoTracking()
                .Where(o => o.Status != "Cancelled");

            if (from.HasValue)
                ordersQuery = ordersQuery.Where(o => o.OrderDate >= from.Value);
            if (toExclusive.HasValue)
                ordersQuery = ordersQuery.Where(o => o.OrderDate < toExclusive.Value);

            var orderAgg = await ordersQuery
                .GroupBy(o => 1)
                .Select(g => new
                {
                    OrdersCount = g.Count(),
                    SubTotal = g.Sum(x => x.SubTotal),
                    DiscountTotal = g.Sum(x => x.DiscountAmount),
                    TaxTotal = g.Sum(x => x.TaxAmount),
                    GrossTotal = g.Sum(x => x.TotalAmount),
                    PaidTotal = g.Sum(x => x.PaidAmount),
                    OutstandingBalance = g.Sum(x => x.TotalAmount - x.PaidAmount)
                })
                .FirstOrDefaultAsync();

            var returnsQuery = _context.SalesReturns.AsNoTracking();
            if (from.HasValue)
                returnsQuery = returnsQuery.Where(r => r.ReturnDate >= from.Value);
            if (toExclusive.HasValue)
                returnsQuery = returnsQuery.Where(r => r.ReturnDate < toExclusive.Value);

            var returnAgg = await returnsQuery
                .GroupBy(r => 1)
                .Select(g => new
                {
                    ReturnsCount = g.Count(),
                    ReturnedUnits = g.Sum(x => x.Quantity),
                    RefundTotal = g.Sum(x => x.RefundAmount)
                })
                .FirstOrDefaultAsync();

            var grossTotal = orderAgg?.GrossTotal ?? 0m;
            var refundTotal = returnAgg?.RefundTotal ?? 0m;

            return Ok(new
            {
                Currency = "EGP",
                Period = new { From = from, To = to },
                OrdersCount = orderAgg?.OrdersCount ?? 0,
                SubTotalBeforeDiscount = orderAgg?.SubTotal ?? 0m,
                TotalDiscounts = orderAgg?.DiscountTotal ?? 0m,
                TotalTaxVAT = orderAgg?.TaxTotal ?? 0m,
                GrossSalesIncludingVAT = grossTotal,
                TotalCollected = orderAgg?.PaidTotal ?? 0m,
                OutstandingReceivable = orderAgg?.OutstandingBalance ?? 0m,
                ReturnsCount = returnAgg?.ReturnsCount ?? 0,
                TotalRefunded = refundTotal,
                NetSalesIncludingVAT = grossTotal - refundTotal
            });
        }

        [HttpGet("monthly-financial-summary")]
        public async Task<IActionResult> GetMonthlyFinancialSummary([FromQuery] DateTime? from, [FromQuery] DateTime? to)
        {
            var toExclusive = NormalizeToDate(to);

            var query = _context.JournalEntryLines
                .AsNoTracking()
                .Where(l => l.JournalEntry.IsPosted &&
                           (l.Account.AccountType == "Revenue" || l.Account.AccountType == "Expense"));

            if (from.HasValue)
                query = query.Where(l => l.JournalEntry.EntryDate >= from.Value);
            if (toExclusive.HasValue)
                query = query.Where(l => l.JournalEntry.EntryDate < toExclusive.Value);

            var monthlyRaw = await query
                .GroupBy(l => new
                {
                    l.JournalEntry.EntryDate.Year,
                    l.JournalEntry.EntryDate.Month,
                    l.Account.AccountType,
                    l.Account.AccountCode
                })
                .Select(g => new
                {
                    g.Key.Year,
                    g.Key.Month,
                    g.Key.AccountType,
                    g.Key.AccountCode,
                    Debit = g.Sum(x => x.DebitAmount),
                    Credit = g.Sum(x => x.CreditAmount)
                })
                .ToListAsync();

            var months = monthlyRaw
                .GroupBy(x => new { x.Year, x.Month })
                .OrderBy(g => g.Key.Year)
                .ThenBy(g => g.Key.Month)
                .Select(g =>
                {
                    var grossRev = g.Where(x => x.AccountCode == "4010").Sum(x => x.Credit - x.Debit);
                    var returns = g.Where(x => x.AccountCode == "4020").Sum(x => x.Debit - x.Credit);
                    var netRev = grossRev - returns;
                    var cogs = g.Where(x => x.AccountCode == "5010").Sum(x => x.Debit - x.Credit);
                    var opex = g.Where(x => x.AccountType == "Expense" && x.AccountCode != "5010").Sum(x => x.Debit - x.Credit);
                    var grossProfit = netRev - cogs;
                    var netProfit = grossProfit - opex;
                    return new
                    {
                        g.Key.Year,
                        g.Key.Month,
                        Period = $"{g.Key.Year:D4}-{g.Key.Month:D2}",
                        GrossRevenue = grossRev,
                        SalesReturns = returns,
                        NetRevenue = netRev,
                        COGS = cogs,
                        GrossProfit = grossProfit,
                        OperatingExpenses = opex,
                        NetProfit = netProfit
                    };
                })
                .ToList();

            return Ok(new
            {
                Currency = "EGP",
                Period = new { From = from, To = to },
                MonthsCount = months.Count,
                Months = months
            });
        }
    }
}
