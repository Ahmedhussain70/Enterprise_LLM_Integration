using API_System.Data;
using Microsoft.AspNetCore.Mvc;
using Microsoft.EntityFrameworkCore;

namespace API_System.Controllers
{
    [ApiController]
    [Route("api/ai")]
    public class AIController : ControllerBase
    {
        private readonly ApplicationDbContext _context;

        public AIController(ApplicationDbContext context)
        {
            _context = context;
        }

        private static DateTime? NormalizeToDate(DateTime? to) =>
            to.HasValue
                ? (to.Value.TimeOfDay == TimeSpan.Zero ? to.Value.Date.AddDays(1) : to.Value.AddTicks(1))
                : null;

        [HttpGet("health")]
        public async Task<IActionResult> GetHealth()
        {
            var canConnect = await _context.Database.CanConnectAsync();

            if (!canConnect)
            {
                return StatusCode(StatusCodes.Status503ServiceUnavailable, new
                {
                    Status = "Unhealthy",
                    DatabaseConnected = false,
                    Company = "Alpha Trading Company",
                    Currency = "EGP",
                    UtcTimestamp = DateTime.UtcNow
                });
            }

            return Ok(new
            {
                Status = "Healthy",
                DatabaseConnected = true,
                Company = "Alpha Trading Company",
                Country = "Egypt",
                Currency = "EGP",
                UtcTimestamp = DateTime.UtcNow
            });
        }

        [HttpGet("data-summary")]
        public async Task<IActionResult> GetDataSummary()
        {
            var minOrderDate = await _context.SalesOrders.AsNoTracking().MinAsync(o => (DateTime?)o.OrderDate);
            var maxOrderDate = await _context.SalesOrders.AsNoTracking().MaxAsync(o => (DateTime?)o.OrderDate);

            var counts = new
            {
                Categories = await _context.Categories.AsNoTracking().CountAsync(),
                Warehouses = await _context.Warehouses.AsNoTracking().CountAsync(),
                Products = await _context.Products.AsNoTracking().CountAsync(),
                Customers = await _context.Customers.AsNoTracking().CountAsync(),
                Suppliers = await _context.Suppliers.AsNoTracking().CountAsync(),
                SalesOrders = await _context.SalesOrders.AsNoTracking().CountAsync(),
                SalesOrderItems = await _context.SalesOrderItems.AsNoTracking().CountAsync(),
                PurchaseOrders = await _context.PurchaseOrders.AsNoTracking().CountAsync(),
                PurchaseOrderItems = await _context.PurchaseOrderItems.AsNoTracking().CountAsync(),
                SalesReturns = await _context.SalesReturns.AsNoTracking().CountAsync(),
                Payments = await _context.Payments.AsNoTracking().CountAsync(),
                StockMovements = await _context.StockMovements.AsNoTracking().CountAsync(),
                Accounts = await _context.Accounts.AsNoTracking().CountAsync(),
                JournalEntries = await _context.JournalEntries.AsNoTracking().CountAsync(),
                JournalEntryLines = await _context.JournalEntryLines.AsNoTracking().CountAsync()
            };

            var totalReceivable = await _context.Customers.AsNoTracking().SumAsync(c => (decimal?)c.CurrentBalance) ?? 0m;
            var totalPayable = await _context.Suppliers.AsNoTracking().SumAsync(s => (decimal?)s.CurrentBalance) ?? 0m;
            var inventoryCostValue = await _context.StockLevels
                .AsNoTracking()
                .SumAsync(sl => (decimal?)(sl.QuantityOnHand * sl.Product.PurchasePrice)) ?? 0m;

            return Ok(new
            {
                Company = "Alpha Trading Company",
                Country = "Egypt",
                Currency = "EGP",
                DataCoverage = new { From = minOrderDate, To = maxOrderDate },
                RecordCounts = counts,
                KeySnapshot = new
                {
                    TotalAccountsReceivable = totalReceivable,
                    TotalAccountsPayable = totalPayable,
                    CurrentInventoryCostValuation = inventoryCostValue
                }
            });
        }

        [HttpGet("accounting-context")]
        public async Task<IActionResult> GetAccountingContext([FromQuery] DateTime? from, [FromQuery] DateTime? to)
        {
            var toExclusive = NormalizeToDate(to);

            var periodLines = _context.JournalEntryLines
                .AsNoTracking()
                .Where(l => l.JournalEntry.IsPosted);

            if (from.HasValue) periodLines = periodLines.Where(l => l.JournalEntry.EntryDate >= from.Value);
            if (toExclusive.HasValue) periodLines = periodLines.Where(l => l.JournalEntry.EntryDate < toExclusive.Value);

            var periodAgg = await periodLines
                .GroupBy(l => new
                {
                    l.JournalEntry.EntryDate.Year,
                    l.JournalEntry.EntryDate.Month,
                    l.Account.AccountCode,
                    l.Account.AccountName,
                    l.Account.AccountType
                })
                .Select(g => new
                {
                    g.Key.Year,
                    g.Key.Month,
                    g.Key.AccountCode,
                    g.Key.AccountName,
                    g.Key.AccountType,
                    Debit = g.Sum(x => x.DebitAmount),
                    Credit = g.Sum(x => x.CreditAmount)
                })
                .ToListAsync();

            var grossRevenue = periodAgg.Where(x => x.AccountCode == "4010").Sum(x => x.Credit - x.Debit);
            var salesReturns = periodAgg.Where(x => x.AccountCode == "4020").Sum(x => x.Debit - x.Credit);
            var netRevenue = grossRevenue - salesReturns;
            var cogs = periodAgg.Where(x => x.AccountCode == "5010").Sum(x => x.Debit - x.Credit);
            var grossProfit = netRevenue - cogs;
            var opexBreakdown = periodAgg
                .Where(x => x.AccountType == "Expense" && x.AccountCode != "5010")
                .GroupBy(x => new { x.AccountCode, x.AccountName })
                .Select(g => new
                {
                    g.Key.AccountCode,
                    g.Key.AccountName,
                    Amount = g.Sum(x => x.Debit - x.Credit)
                })
                .OrderByDescending(x => x.Amount)
                .ToList();
            var totalOpex = opexBreakdown.Sum(x => x.Amount);
            var netProfit = grossProfit - totalOpex;

            var monthlyTrend = periodAgg
                .Where(x => x.AccountType == "Revenue" || x.AccountType == "Expense")
                .GroupBy(x => new { x.Year, x.Month })
                .OrderBy(g => g.Key.Year)
                .ThenBy(g => g.Key.Month)
                .Select(g =>
                {
                    var rev = g.Where(x => x.AccountCode == "4010").Sum(x => x.Credit - x.Debit)
                            - g.Where(x => x.AccountCode == "4020").Sum(x => x.Debit - x.Credit);
                    var mCogs = g.Where(x => x.AccountCode == "5010").Sum(x => x.Debit - x.Credit);
                    var mOpex = g.Where(x => x.AccountType == "Expense" && x.AccountCode != "5010").Sum(x => x.Debit - x.Credit);
                    return new
                    {
                        Period = $"{g.Key.Year:D4}-{g.Key.Month:D2}",
                        NetRevenue = rev,
                        COGS = mCogs,
                        OperatingExpenses = mOpex,
                        NetProfit = rev - mCogs - mOpex
                    };
                })
                .ToList();

            // Point-in-time balance sheet accounts (as of `to`, or current)
            var bsLines = _context.JournalEntryLines
                .AsNoTracking()
                .Where(l => l.JournalEntry.IsPosted);
            if (toExclusive.HasValue) bsLines = bsLines.Where(l => l.JournalEntry.EntryDate < toExclusive.Value);

            var bsGrouped = await bsLines
                .GroupBy(l => new { l.Account.AccountCode, l.Account.AccountName, l.Account.AccountType })
                .Select(g => new
                {
                    g.Key.AccountCode,
                    g.Key.AccountName,
                    g.Key.AccountType,
                    Debit = g.Sum(x => x.DebitAmount),
                    Credit = g.Sum(x => x.CreditAmount)
                })
                .ToListAsync();

            decimal BsBal(string code, bool creditNormal = false)
            {
                var row = bsGrouped.FirstOrDefault(x => x.AccountCode == code);
                if (row == null) return 0m;
                return creditNormal ? row.Credit - row.Debit : row.Debit - row.Credit;
            }

            var paymentsQuery = _context.Payments.AsNoTracking();
            if (from.HasValue) paymentsQuery = paymentsQuery.Where(p => p.PaymentDate >= from.Value);
            if (toExclusive.HasValue) paymentsQuery = paymentsQuery.Where(p => p.PaymentDate < toExclusive.Value);

            var paymentsSummary = await paymentsQuery
                .GroupBy(p => new { p.PaymentType, p.PaymentMethod })
                .Select(g => new
                {
                    g.Key.PaymentType,
                    g.Key.PaymentMethod,
                    Count = g.Count(),
                    TotalAmount = g.Sum(x => x.Amount)
                })
                .OrderByDescending(x => x.TotalAmount)
                .ToListAsync();

            var topDebtors = await _context.Customers
                .AsNoTracking()
                .Where(c => c.CurrentBalance > 0)
                .OrderByDescending(c => c.CurrentBalance)
                .Take(10)
                .Select(c => new
                {
                    c.Id,
                    c.Code,
                    c.Name,
                    c.City,
                    c.CurrentBalance,
                    c.CreditLimit
                })
                .ToListAsync();

            var topCreditors = await _context.Suppliers
                .AsNoTracking()
                .Where(s => s.CurrentBalance > 0)
                .OrderByDescending(s => s.CurrentBalance)
                .Take(5)
                .Select(s => new
                {
                    s.Id,
                    s.Code,
                    s.Name,
                    s.City,
                    s.CurrentBalance
                })
                .ToListAsync();

            return Ok(new
            {
                Company = "Alpha Trading Company",
                Currency = "EGP",
                Period = new { From = from, To = to },
                IncomeStatement = new
                {
                    GrossSalesRevenue = grossRevenue,
                    SalesReturns = salesReturns,
                    NetRevenue = netRevenue,
                    CostOfGoodsSold = cogs,
                    GrossProfit = grossProfit,
                    GrossMarginPercent = netRevenue != 0 ? Math.Round(grossProfit / netRevenue * 100m, 2) : 0m,
                    TotalOperatingExpenses = totalOpex,
                    OperatingExpensesBreakdown = opexBreakdown,
                    NetProfit = netProfit,
                    NetMarginPercent = netRevenue != 0 ? Math.Round(netProfit / netRevenue * 100m, 2) : 0m
                },
                FinancialPosition = new
                {
                    CashOnHand = BsBal("1010"),
                    BankBalance = BsBal("1020"),
                    TotalCashAndBank = BsBal("1010") + BsBal("1020"),
                    AccountsReceivableGL = BsBal("1100"),
                    InventoryAssetGL = BsBal("1200"),
                    AccountsPayableGL = BsBal("2010", true),
                    VATOutputPayable = BsBal("2100", true),
                    VATInputRecoverable = BsBal("1300")
                },
                PaymentsSummary = paymentsSummary,
                TopCustomerReceivables = topDebtors,
                TopSupplierPayables = topCreditors,
                MonthlyFinancialTrend = monthlyTrend
            });
        }

        [HttpGet("inventory-context")]
        public async Task<IActionResult> GetInventoryContext(
            [FromQuery] DateTime? from,
            [FromQuery] DateTime? to,
            [FromQuery] int? categoryId,
            [FromQuery] int? warehouseId)
        {
            var toExclusive = NormalizeToDate(to);

            var stockQuery = _context.StockLevels.AsNoTracking();
            if (categoryId.HasValue) stockQuery = stockQuery.Where(sl => sl.Product.CategoryId == categoryId.Value);
            if (warehouseId.HasValue) stockQuery = stockQuery.Where(sl => sl.WarehouseId == warehouseId.Value);

            var byWarehouse = await stockQuery
                .GroupBy(sl => new { sl.WarehouseId, sl.Warehouse.Code, sl.Warehouse.Name })
                .Select(g => new
                {
                    g.Key.WarehouseId,
                    g.Key.Code,
                    g.Key.Name,
                    TotalUnits = g.Sum(x => x.QuantityOnHand),
                    CostValuation = g.Sum(x => x.QuantityOnHand * x.Product.PurchasePrice),
                    RetailValuation = g.Sum(x => x.QuantityOnHand * x.Product.SellingPrice)
                })
                .OrderBy(x => x.Code)
                .ToListAsync();

            var byCategory = await stockQuery
                .GroupBy(sl => new { sl.Product.CategoryId, sl.Product.Category.Name })
                .Select(g => new
                {
                    g.Key.CategoryId,
                    CategoryName = g.Key.Name,
                    TotalUnits = g.Sum(x => x.QuantityOnHand),
                    CostValuation = g.Sum(x => x.QuantityOnHand * x.Product.PurchasePrice),
                    RetailValuation = g.Sum(x => x.QuantityOnHand * x.Product.SellingPrice)
                })
                .OrderByDescending(x => x.CostValuation)
                .ToListAsync();

            var productsQuery = _context.Products.AsNoTracking().Where(p => p.IsActive);
            if (categoryId.HasValue) productsQuery = productsQuery.Where(p => p.CategoryId == categoryId.Value);

            var lowStockItems = await productsQuery
                .Select(p => new
                {
                    p.Id,
                    p.SKU,
                    p.Name,
                    CategoryName = p.Category.Name,
                    p.ReorderLevel,
                    p.PurchasePrice,
                    QuantityOnHand = warehouseId.HasValue
                        ? p.StockLevels.Where(sl => sl.WarehouseId == warehouseId.Value).Sum(sl => (int?)sl.QuantityOnHand) ?? 0
                        : p.StockLevels.Sum(sl => (int?)sl.QuantityOnHand) ?? 0
                })
                .Where(x => x.QuantityOnHand <= x.ReorderLevel)
                .OrderBy(x => x.QuantityOnHand - x.ReorderLevel)
                .Take(20)
                .ToListAsync();

            var salesItemsQuery = _context.SalesOrderItems
                .AsNoTracking()
                .Where(i => i.SalesOrder.Status != "Cancelled");
            if (from.HasValue) salesItemsQuery = salesItemsQuery.Where(i => i.SalesOrder.OrderDate >= from.Value);
            if (toExclusive.HasValue) salesItemsQuery = salesItemsQuery.Where(i => i.SalesOrder.OrderDate < toExclusive.Value);
            if (categoryId.HasValue) salesItemsQuery = salesItemsQuery.Where(i => i.Product.CategoryId == categoryId.Value);
            if (warehouseId.HasValue) salesItemsQuery = salesItemsQuery.Where(i => i.SalesOrder.WarehouseId == warehouseId.Value);

            var topSelling = await salesItemsQuery
                .GroupBy(i => new { i.ProductId, i.Product.SKU, i.Product.Name, CategoryName = i.Product.Category.Name })
                .Select(g => new
                {
                    g.Key.ProductId,
                    g.Key.SKU,
                    g.Key.Name,
                    g.Key.CategoryName,
                    UnitsSold = g.Sum(x => x.Quantity),
                    Revenue = g.Sum(x => x.LineTotal),
                    GrossProfit = g.Sum(x => x.LineTotal - x.Quantity * x.UnitCost)
                })
                .OrderByDescending(x => x.UnitsSold)
                .Take(10)
                .ToListAsync();

            var slowFrom = from ?? new DateTime(2026, 9, 1);
            var slowMoving = await productsQuery
                .Select(p => new
                {
                    p.Id,
                    p.SKU,
                    p.Name,
                    CategoryName = p.Category.Name,
                    CurrentStock = warehouseId.HasValue
                        ? p.StockLevels.Where(sl => sl.WarehouseId == warehouseId.Value).Sum(sl => (int?)sl.QuantityOnHand) ?? 0
                        : p.StockLevels.Sum(sl => (int?)sl.QuantityOnHand) ?? 0,
                    StockCostValue = (warehouseId.HasValue
                        ? p.StockLevels.Where(sl => sl.WarehouseId == warehouseId.Value).Sum(sl => (int?)sl.QuantityOnHand) ?? 0
                        : p.StockLevels.Sum(sl => (int?)sl.QuantityOnHand) ?? 0) * p.PurchasePrice,
                    UnitsSoldInPeriod = p.SalesOrderItems
                        .Where(i => i.SalesOrder.Status != "Cancelled" &&
                                    i.SalesOrder.OrderDate >= slowFrom &&
                                    (!toExclusive.HasValue || i.SalesOrder.OrderDate < toExclusive.Value))
                        .Sum(i => (int?)i.Quantity) ?? 0
                })
                .OrderBy(x => x.UnitsSoldInPeriod)
                .ThenByDescending(x => x.StockCostValue)
                .Take(10)
                .ToListAsync();

            var movementQuery = _context.StockMovements.AsNoTracking();
            if (from.HasValue) movementQuery = movementQuery.Where(sm => sm.MovementDate >= from.Value);
            if (toExclusive.HasValue) movementQuery = movementQuery.Where(sm => sm.MovementDate < toExclusive.Value);
            if (categoryId.HasValue) movementQuery = movementQuery.Where(sm => sm.Product.CategoryId == categoryId.Value);
            if (warehouseId.HasValue) movementQuery = movementQuery.Where(sm => sm.WarehouseId == warehouseId.Value);

            var movementSummary = await movementQuery
                .GroupBy(sm => sm.MovementType)
                .Select(g => new
                {
                    MovementType = g.Key,
                    MovementsCount = g.Count(),
                    NetQuantityChange = g.Sum(x => x.QuantityChange)
                })
                .ToListAsync();

            return Ok(new
            {
                Company = "Alpha Trading Company",
                Currency = "EGP",
                Filters = new { From = from, To = to, CategoryId = categoryId, WarehouseId = warehouseId },
                ValuationSummary = new
                {
                    TotalActiveProducts = await productsQuery.CountAsync(),
                    TotalUnitsOnHand = byWarehouse.Sum(w => w.TotalUnits),
                    TotalCostValuation = byWarehouse.Sum(w => w.CostValuation),
                    TotalRetailValuation = byWarehouse.Sum(w => w.RetailValuation)
                },
                ValuationByWarehouse = byWarehouse,
                ValuationByCategory = byCategory,
                LowStockAlerts = new
                {
                    Count = lowStockItems.Count,
                    Items = lowStockItems
                },
                TopSellingProducts = topSelling,
                SlowMovingProducts = slowMoving,
                StockMovementsSummary = movementSummary
            });
        }

        [HttpGet("orders-context")]
        public async Task<IActionResult> GetOrdersContext(
            [FromQuery] DateTime? from,
            [FromQuery] DateTime? to,
            [FromQuery] int? customerId,
            [FromQuery] int? supplierId)
        {
            var toExclusive = NormalizeToDate(to);

            var soQuery = _context.SalesOrders.AsNoTracking();
            if (from.HasValue) soQuery = soQuery.Where(so => so.OrderDate >= from.Value);
            if (toExclusive.HasValue) soQuery = soQuery.Where(so => so.OrderDate < toExclusive.Value);
            if (customerId.HasValue) soQuery = soQuery.Where(so => so.CustomerId == customerId.Value);

            var salesStatusSummary = await soQuery
                .GroupBy(so => so.Status)
                .Select(g => new { Status = g.Key, Count = g.Count(), TotalAmount = g.Sum(x => x.TotalAmount) })
                .ToListAsync();

            var monthlySales = await soQuery
                .Where(so => so.Status != "Cancelled")
                .GroupBy(so => new { so.OrderDate.Year, so.OrderDate.Month })
                .Select(g => new
                {
                    g.Key.Year,
                    g.Key.Month,
                    OrdersCount = g.Count(),
                    TotalSales = g.Sum(x => x.TotalAmount),
                    TotalCollected = g.Sum(x => x.PaidAmount)
                })
                .OrderBy(x => x.Year)
                .ThenBy(x => x.Month)
                .ToListAsync();

            var topCustomers = await soQuery
                .Where(so => so.Status != "Cancelled")
                .GroupBy(so => new { so.CustomerId, so.Customer.Code, so.Customer.Name, so.Customer.City, so.Customer.CurrentBalance })
                .Select(g => new
                {
                    g.Key.CustomerId,
                    g.Key.Code,
                    g.Key.Name,
                    g.Key.City,
                    OrdersCount = g.Count(),
                    TotalSales = g.Sum(x => x.TotalAmount),
                    CurrentOutstandingBalance = g.Key.CurrentBalance
                })
                .OrderByDescending(x => x.TotalSales)
                .Take(10)
                .ToListAsync();

            var unpaidSalesOrders = await soQuery
                .Where(so => so.Status != "Cancelled" && so.TotalAmount > so.PaidAmount)
                .OrderByDescending(so => so.TotalAmount - so.PaidAmount)
                .Take(10)
                .Select(so => new
                {
                    so.Id,
                    so.OrderNumber,
                    CustomerName = so.Customer.Name,
                    so.OrderDate,
                    so.DueDate,
                    so.PaymentStatus,
                    so.TotalAmount,
                    so.PaidAmount,
                    BalanceDue = so.TotalAmount - so.PaidAmount
                })
                .ToListAsync();

            var poQuery = _context.PurchaseOrders.AsNoTracking();
            if (from.HasValue) poQuery = poQuery.Where(po => po.OrderDate >= from.Value);
            if (toExclusive.HasValue) poQuery = poQuery.Where(po => po.OrderDate < toExclusive.Value);
            if (supplierId.HasValue) poQuery = poQuery.Where(po => po.SupplierId == supplierId.Value);

            var purchaseStatusSummary = await poQuery
                .GroupBy(po => po.Status)
                .Select(g => new { Status = g.Key, Count = g.Count(), TotalAmount = g.Sum(x => x.TotalAmount) })
                .ToListAsync();

            var monthlyPurchases = await poQuery
                .Where(po => po.Status == "Received")
                .GroupBy(po => new { po.OrderDate.Year, po.OrderDate.Month })
                .Select(g => new
                {
                    g.Key.Year,
                    g.Key.Month,
                    OrdersCount = g.Count(),
                    TotalPurchases = g.Sum(x => x.TotalAmount),
                    TotalPaid = g.Sum(x => x.PaidAmount)
                })
                .OrderBy(x => x.Year)
                .ThenBy(x => x.Month)
                .ToListAsync();

            var topSuppliers = await poQuery
                .Where(po => po.Status == "Received")
                .GroupBy(po => new { po.SupplierId, po.Supplier.Code, po.Supplier.Name, po.Supplier.CurrentBalance })
                .Select(g => new
                {
                    g.Key.SupplierId,
                    g.Key.Code,
                    g.Key.Name,
                    OrdersCount = g.Count(),
                    TotalPurchases = g.Sum(x => x.TotalAmount),
                    CurrentOutstandingPayable = g.Key.CurrentBalance
                })
                .OrderByDescending(x => x.TotalPurchases)
                .Take(10)
                .ToListAsync();

            var srQuery = _context.SalesReturns.AsNoTracking();
            if (from.HasValue) srQuery = srQuery.Where(sr => sr.ReturnDate >= from.Value);
            if (toExclusive.HasValue) srQuery = srQuery.Where(sr => sr.ReturnDate < toExclusive.Value);
            if (customerId.HasValue) srQuery = srQuery.Where(sr => sr.CustomerId == customerId.Value);

            var returnsSummary = await srQuery
                .GroupBy(sr => 1)
                .Select(g => new
                {
                    ReturnsCount = g.Count(),
                    TotalReturnedUnits = g.Sum(x => x.Quantity),
                    TotalRefundAmount = g.Sum(x => x.RefundAmount)
                })
                .FirstOrDefaultAsync();

            return Ok(new
            {
                Company = "Alpha Trading Company",
                Currency = "EGP",
                Filters = new { From = from, To = to, CustomerId = customerId, SupplierId = supplierId },
                SalesSummary = new
                {
                    ActiveOrdersCount = monthlySales.Sum(m => m.OrdersCount),
                    TotalSalesAmount = monthlySales.Sum(m => m.TotalSales),
                    TotalCollected = monthlySales.Sum(m => m.TotalCollected),
                    StatusBreakdown = salesStatusSummary
                },
                MonthlySalesTrend = monthlySales.Select(m => new
                {
                    Period = $"{m.Year:D4}-{m.Month:D2}",
                    m.OrdersCount,
                    m.TotalSales,
                    m.TotalCollected
                }),
                PurchaseSummary = new
                {
                    ReceivedOrdersCount = monthlyPurchases.Sum(m => m.OrdersCount),
                    TotalPurchaseAmount = monthlyPurchases.Sum(m => m.TotalPurchases),
                    TotalPaid = monthlyPurchases.Sum(m => m.TotalPaid),
                    StatusBreakdown = purchaseStatusSummary
                },
                MonthlyPurchaseTrend = monthlyPurchases.Select(m => new
                {
                    Period = $"{m.Year:D4}-{m.Month:D2}",
                    m.OrdersCount,
                    m.TotalPurchases,
                    m.TotalPaid
                }),
                TopCustomers = topCustomers,
                TopSuppliers = topSuppliers,
                TopUnpaidSalesOrders = unpaidSalesOrders,
                SalesReturnsSummary = returnsSummary ?? new { ReturnsCount = 0, TotalReturnedUnits = 0, TotalRefundAmount = 0m }
            });
        }
    }
}
