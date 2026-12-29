using API_System.Data;
using Microsoft.AspNetCore.Mvc;
using Microsoft.EntityFrameworkCore;

namespace API_System.Controllers
{
    [ApiController]
    [Route("api/orders")]
    public class OrdersController : ControllerBase
    {
        private readonly ApplicationDbContext _context;

        public OrdersController(ApplicationDbContext context)
        {
            _context = context;
        }

        private static DateTime? NormalizeToDate(DateTime? to) =>
            to.HasValue
                ? (to.Value.TimeOfDay == TimeSpan.Zero ? to.Value.Date.AddDays(1) : to.Value.AddTicks(1))
                : null;

        [HttpGet]
        public async Task<IActionResult> GetOrders(
            [FromQuery] DateTime? from,
            [FromQuery] DateTime? to,
            [FromQuery] string? status,
            [FromQuery] string? paymentStatus,
            [FromQuery] int? customerId,
            [FromQuery] int? supplierId,
            [FromQuery] int page = 1,
            [FromQuery] int pageSize = 20)
        {
            page = Math.Max(1, page);
            pageSize = Math.Clamp(pageSize, 1, 100);
            var toExclusive = NormalizeToDate(to);

            if (supplierId.HasValue && !customerId.HasValue)
            {
                var poQuery = _context.PurchaseOrders
                    .AsNoTracking()
                    .Where(po => po.SupplierId == supplierId.Value);

                if (from.HasValue)
                    poQuery = poQuery.Where(po => po.OrderDate >= from.Value);
                if (toExclusive.HasValue)
                    poQuery = poQuery.Where(po => po.OrderDate < toExclusive.Value);
                if (!string.IsNullOrWhiteSpace(status))
                    poQuery = poQuery.Where(po => po.Status == status);
                if (!string.IsNullOrWhiteSpace(paymentStatus))
                    poQuery = poQuery.Where(po => po.PaymentStatus == paymentStatus);

                var poCount = await poQuery.CountAsync();
                var poItems = await poQuery
                    .OrderByDescending(po => po.OrderDate)
                    .ThenByDescending(po => po.Id)
                    .Skip((page - 1) * pageSize)
                    .Take(pageSize)
                    .Select(po => new
                    {
                        OrderType = "PurchaseOrder",
                        po.Id,
                        po.OrderNumber,
                        PartyId = po.SupplierId,
                        PartyName = po.Supplier.Name,
                        WarehouseName = po.Warehouse.Name,
                        po.OrderDate,
                        po.Status,
                        po.PaymentStatus,
                        po.TotalAmount,
                        po.PaidAmount,
                        BalanceDue = po.Status == "Cancelled" ? 0m : po.TotalAmount - po.PaidAmount,
                        po.Currency
                    })
                    .ToListAsync();

                return Ok(new
                {
                    OrderType = "PurchaseOrder",
                    TotalCount = poCount,
                    Page = page,
                    PageSize = pageSize,
                    TotalPages = (int)Math.Ceiling(poCount / (double)pageSize),
                    Items = poItems
                });
            }

            var soQuery = _context.SalesOrders.AsNoTracking();

            if (from.HasValue)
                soQuery = soQuery.Where(so => so.OrderDate >= from.Value);
            if (toExclusive.HasValue)
                soQuery = soQuery.Where(so => so.OrderDate < toExclusive.Value);
            if (!string.IsNullOrWhiteSpace(status))
                soQuery = soQuery.Where(so => so.Status == status);
            if (!string.IsNullOrWhiteSpace(paymentStatus))
                soQuery = soQuery.Where(so => so.PaymentStatus == paymentStatus);
            if (customerId.HasValue)
                soQuery = soQuery.Where(so => so.CustomerId == customerId.Value);

            var totalCount = await soQuery.CountAsync();

            var items = await soQuery
                .OrderByDescending(so => so.OrderDate)
                .ThenByDescending(so => so.Id)
                .Skip((page - 1) * pageSize)
                .Take(pageSize)
                .Select(so => new
                {
                    OrderType = "SalesOrder",
                    so.Id,
                    so.OrderNumber,
                    PartyId = so.CustomerId,
                    PartyName = so.Customer.Name,
                    CustomerCity = so.Customer.City,
                    WarehouseName = so.Warehouse.Name,
                    so.OrderDate,
                    so.DueDate,
                    so.Status,
                    so.PaymentStatus,
                    so.SubTotal,
                    so.DiscountAmount,
                    so.TaxAmount,
                    so.TotalAmount,
                    so.PaidAmount,
                    BalanceDue = so.Status == "Cancelled" ? 0m : so.TotalAmount - so.PaidAmount,
                    ItemsCount = so.Items.Count,
                    so.Currency
                })
                .ToListAsync();

            return Ok(new
            {
                OrderType = "SalesOrder",
                TotalCount = totalCount,
                Page = page,
                PageSize = pageSize,
                TotalPages = (int)Math.Ceiling(totalCount / (double)pageSize),
                Items = items
            });
        }

        [HttpGet("{id:int}")]
        public async Task<IActionResult> GetOrderById(int id)
        {
            var order = await _context.SalesOrders
                .AsNoTracking()
                .Where(so => so.Id == id)
                .Select(so => new
                {
                    so.Id,
                    so.OrderNumber,
                    so.OrderDate,
                    so.DueDate,
                    so.Status,
                    so.PaymentStatus,
                    so.SubTotal,
                    so.DiscountAmount,
                    so.TaxAmount,
                    so.TotalAmount,
                    so.PaidAmount,
                    BalanceDue = so.Status == "Cancelled" ? 0m : so.TotalAmount - so.PaidAmount,
                    so.Currency,
                    so.Notes,
                    Customer = new
                    {
                        so.Customer.Id,
                        so.Customer.Code,
                        so.Customer.Name,
                        so.Customer.City,
                        so.Customer.Phone,
                        so.Customer.Email
                    },
                    Warehouse = new
                    {
                        so.Warehouse.Id,
                        so.Warehouse.Code,
                        so.Warehouse.Name
                    },
                    Items = so.Items.Select(i => new
                    {
                        i.Id,
                        i.ProductId,
                        SKU = i.Product.SKU,
                        ProductName = i.Product.Name,
                        i.Quantity,
                        i.UnitPrice,
                        i.LineTotal
                    }).ToList(),
                    Payments = so.Payments
                        .OrderBy(p => p.PaymentDate)
                        .Select(p => new
                        {
                            p.Id,
                            p.PaymentNumber,
                            p.PaymentDate,
                            p.Amount,
                            p.PaymentMethod,
                            p.ReferenceNumber
                        }).ToList(),
                    Returns = so.SalesReturns
                        .OrderBy(r => r.ReturnDate)
                        .Select(r => new
                        {
                            r.Id,
                            r.ReturnNumber,
                            r.ReturnDate,
                            ProductName = r.Product.Name,
                            r.Quantity,
                            r.RefundAmount,
                            r.Reason,
                            r.Status
                        }).ToList()
                })
                .FirstOrDefaultAsync();

            if (order == null)
                return NotFound(new { Message = $"Sales order {id} not found." });

            return Ok(order);
        }

        [HttpGet("overview")]
        public async Task<IActionResult> GetOverview([FromQuery] DateTime? from, [FromQuery] DateTime? to)
        {
            var toExclusive = NormalizeToDate(to);

            var soQuery = _context.SalesOrders.AsNoTracking();
            if (from.HasValue) soQuery = soQuery.Where(o => o.OrderDate >= from.Value);
            if (toExclusive.HasValue) soQuery = soQuery.Where(o => o.OrderDate < toExclusive.Value);

            var salesStats = await soQuery
                .GroupBy(o => 1)
                .Select(g => new
                {
                    TotalOrders = g.Count(),
                    ActiveOrders = g.Count(x => x.Status != "Cancelled"),
                    CancelledOrders = g.Count(x => x.Status == "Cancelled"),
                    ReturnedOrders = g.Count(x => x.Status == "Returned"),
                    TotalSalesAmount = g.Where(x => x.Status != "Cancelled").Sum(x => (decimal?)x.TotalAmount) ?? 0m,
                    TotalCollected = g.Where(x => x.Status != "Cancelled").Sum(x => (decimal?)x.PaidAmount) ?? 0m,
                    OutstandingReceivable = g.Where(x => x.Status != "Cancelled").Sum(x => (decimal?)(x.TotalAmount - x.PaidAmount)) ?? 0m
                })
                .FirstOrDefaultAsync();

            var poQuery = _context.PurchaseOrders.AsNoTracking();
            if (from.HasValue) poQuery = poQuery.Where(o => o.OrderDate >= from.Value);
            if (toExclusive.HasValue) poQuery = poQuery.Where(o => o.OrderDate < toExclusive.Value);

            var purchaseStats = await poQuery
                .GroupBy(o => 1)
                .Select(g => new
                {
                    TotalOrders = g.Count(),
                    ReceivedOrders = g.Count(x => x.Status == "Received"),
                    PendingOrders = g.Count(x => x.Status == "Pending"),
                    CancelledOrders = g.Count(x => x.Status == "Cancelled"),
                    TotalPurchaseAmount = g.Where(x => x.Status == "Received").Sum(x => (decimal?)x.TotalAmount) ?? 0m,
                    TotalPaid = g.Where(x => x.Status == "Received").Sum(x => (decimal?)x.PaidAmount) ?? 0m,
                    OutstandingPayable = g.Where(x => x.Status == "Received").Sum(x => (decimal?)(x.TotalAmount - x.PaidAmount)) ?? 0m
                })
                .FirstOrDefaultAsync();

            var srQuery = _context.SalesReturns.AsNoTracking();
            if (from.HasValue) srQuery = srQuery.Where(r => r.ReturnDate >= from.Value);
            if (toExclusive.HasValue) srQuery = srQuery.Where(r => r.ReturnDate < toExclusive.Value);

            var returnStats = await srQuery
                .GroupBy(r => 1)
                .Select(g => new
                {
                    ReturnsCount = g.Count(),
                    TotalRefundAmount = g.Sum(x => x.RefundAmount)
                })
                .FirstOrDefaultAsync();

            return Ok(new
            {
                Company = "Alpha Trading Company",
                Currency = "EGP",
                Period = new { From = from, To = to },
                Sales = salesStats ?? new
                {
                    TotalOrders = 0,
                    ActiveOrders = 0,
                    CancelledOrders = 0,
                    ReturnedOrders = 0,
                    TotalSalesAmount = 0m,
                    TotalCollected = 0m,
                    OutstandingReceivable = 0m
                },
                Purchases = purchaseStats ?? new
                {
                    TotalOrders = 0,
                    ReceivedOrders = 0,
                    PendingOrders = 0,
                    CancelledOrders = 0,
                    TotalPurchaseAmount = 0m,
                    TotalPaid = 0m,
                    OutstandingPayable = 0m
                },
                Returns = returnStats ?? new
                {
                    ReturnsCount = 0,
                    TotalRefundAmount = 0m
                }
            });
        }

        [HttpGet("sales")]
        public async Task<IActionResult> GetSalesOrders(
            [FromQuery] DateTime? from,
            [FromQuery] DateTime? to,
            [FromQuery] string? status,
            [FromQuery] string? paymentStatus,
            [FromQuery] int? customerId,
            [FromQuery] int page = 1,
            [FromQuery] int pageSize = 20)
        {
            page = Math.Max(1, page);
            pageSize = Math.Clamp(pageSize, 1, 100);
            var toExclusive = NormalizeToDate(to);

            var query = _context.SalesOrders.AsNoTracking();

            if (from.HasValue)
                query = query.Where(so => so.OrderDate >= from.Value);
            if (toExclusive.HasValue)
                query = query.Where(so => so.OrderDate < toExclusive.Value);
            if (!string.IsNullOrWhiteSpace(status))
                query = query.Where(so => so.Status == status);
            if (!string.IsNullOrWhiteSpace(paymentStatus))
                query = query.Where(so => so.PaymentStatus == paymentStatus);
            if (customerId.HasValue)
                query = query.Where(so => so.CustomerId == customerId.Value);

            var totalCount = await query.CountAsync();

            var items = await query
                .OrderByDescending(so => so.OrderDate)
                .ThenByDescending(so => so.Id)
                .Skip((page - 1) * pageSize)
                .Take(pageSize)
                .Select(so => new
                {
                    so.Id,
                    so.OrderNumber,
                    so.CustomerId,
                    CustomerCode = so.Customer.Code,
                    CustomerName = so.Customer.Name,
                    WarehouseCode = so.Warehouse.Code,
                    so.OrderDate,
                    so.DueDate,
                    so.Status,
                    so.PaymentStatus,
                    so.SubTotal,
                    so.DiscountAmount,
                    so.TaxAmount,
                    so.TotalAmount,
                    so.PaidAmount,
                    BalanceDue = so.Status == "Cancelled" ? 0m : so.TotalAmount - so.PaidAmount,
                    ItemsCount = so.Items.Count,
                    so.Currency
                })
                .ToListAsync();

            return Ok(new
            {
                Currency = "EGP",
                Period = new { From = from, To = to },
                TotalCount = totalCount,
                Page = page,
                PageSize = pageSize,
                TotalPages = (int)Math.Ceiling(totalCount / (double)pageSize),
                Items = items
            });
        }

        [HttpGet("purchases")]
        public async Task<IActionResult> GetPurchaseOrders(
            [FromQuery] DateTime? from,
            [FromQuery] DateTime? to,
            [FromQuery] string? status,
            [FromQuery] string? paymentStatus,
            [FromQuery] int? supplierId,
            [FromQuery] int page = 1,
            [FromQuery] int pageSize = 20)
        {
            page = Math.Max(1, page);
            pageSize = Math.Clamp(pageSize, 1, 100);
            var toExclusive = NormalizeToDate(to);

            var query = _context.PurchaseOrders.AsNoTracking();

            if (from.HasValue)
                query = query.Where(po => po.OrderDate >= from.Value);
            if (toExclusive.HasValue)
                query = query.Where(po => po.OrderDate < toExclusive.Value);
            if (!string.IsNullOrWhiteSpace(status))
                query = query.Where(po => po.Status == status);
            if (!string.IsNullOrWhiteSpace(paymentStatus))
                query = query.Where(po => po.PaymentStatus == paymentStatus);
            if (supplierId.HasValue)
                query = query.Where(po => po.SupplierId == supplierId.Value);

            var totalCount = await query.CountAsync();

            var items = await query
                .OrderByDescending(po => po.OrderDate)
                .ThenByDescending(po => po.Id)
                .Skip((page - 1) * pageSize)
                .Take(pageSize)
                .Select(po => new
                {
                    po.Id,
                    po.OrderNumber,
                    po.SupplierId,
                    SupplierCode = po.Supplier.Code,
                    SupplierName = po.Supplier.Name,
                    WarehouseCode = po.Warehouse.Code,
                    po.OrderDate,
                    po.ExpectedDate,
                    po.Status,
                    po.PaymentStatus,
                    po.SubTotal,
                    po.TaxAmount,
                    po.TotalAmount,
                    po.PaidAmount,
                    BalanceDue = po.Status == "Cancelled" ? 0m : po.TotalAmount - po.PaidAmount,
                    ItemsCount = po.Items.Count,
                    po.Currency
                })
                .ToListAsync();

            return Ok(new
            {
                Currency = "EGP",
                Period = new { From = from, To = to },
                TotalCount = totalCount,
                Page = page,
                PageSize = pageSize,
                TotalPages = (int)Math.Ceiling(totalCount / (double)pageSize),
                Items = items
            });
        }

        [HttpGet("top-customers")]
        public async Task<IActionResult> GetTopCustomers(
            [FromQuery] DateTime? from,
            [FromQuery] DateTime? to,
            [FromQuery] int limit = 10)
        {
            limit = Math.Clamp(limit, 1, 30);
            var toExclusive = NormalizeToDate(to);

            var query = _context.SalesOrders
                .AsNoTracking()
                .Where(so => so.Status != "Cancelled");

            if (from.HasValue)
                query = query.Where(so => so.OrderDate >= from.Value);
            if (toExclusive.HasValue)
                query = query.Where(so => so.OrderDate < toExclusive.Value);

            var topCustomers = await query
                .GroupBy(so => new
                {
                    so.CustomerId,
                    so.Customer.Code,
                    so.Customer.Name,
                    so.Customer.City,
                    so.Customer.CurrentBalance
                })
                .Select(g => new
                {
                    g.Key.CustomerId,
                    g.Key.Code,
                    g.Key.Name,
                    g.Key.City,
                    OrdersCount = g.Count(),
                    TotalSalesAmount = g.Sum(x => x.TotalAmount),
                    TotalPaidInPeriod = g.Sum(x => x.PaidAmount),
                    CurrentOutstandingBalance = g.Key.CurrentBalance,
                    Currency = "EGP"
                })
                .OrderByDescending(x => x.TotalSalesAmount)
                .Take(limit)
                .ToListAsync();

            return Ok(new
            {
                Currency = "EGP",
                Period = new { From = from, To = to },
                Limit = limit,
                Items = topCustomers
            });
        }

        [HttpGet("order-status-summary")]
        public async Task<IActionResult> GetOrderStatusSummary([FromQuery] DateTime? from, [FromQuery] DateTime? to)
        {
            var toExclusive = NormalizeToDate(to);

            var soQuery = _context.SalesOrders.AsNoTracking();
            if (from.HasValue) soQuery = soQuery.Where(o => o.OrderDate >= from.Value);
            if (toExclusive.HasValue) soQuery = soQuery.Where(o => o.OrderDate < toExclusive.Value);

            var salesByStatus = await soQuery
                .GroupBy(o => o.Status)
                .Select(g => new { Status = g.Key, Count = g.Count(), TotalAmount = g.Sum(x => x.TotalAmount) })
                .OrderByDescending(x => x.Count)
                .ToListAsync();

            var salesByPaymentStatus = await soQuery
                .GroupBy(o => o.PaymentStatus)
                .Select(g => new
                {
                    PaymentStatus = g.Key,
                    Count = g.Count(),
                    TotalAmount = g.Sum(x => x.TotalAmount),
                    PaidAmount = g.Sum(x => x.PaidAmount)
                })
                .OrderByDescending(x => x.Count)
                .ToListAsync();

            var poQuery = _context.PurchaseOrders.AsNoTracking();
            if (from.HasValue) poQuery = poQuery.Where(o => o.OrderDate >= from.Value);
            if (toExclusive.HasValue) poQuery = poQuery.Where(o => o.OrderDate < toExclusive.Value);

            var purchasesByStatus = await poQuery
                .GroupBy(o => o.Status)
                .Select(g => new { Status = g.Key, Count = g.Count(), TotalAmount = g.Sum(x => x.TotalAmount) })
                .OrderByDescending(x => x.Count)
                .ToListAsync();

            return Ok(new
            {
                Currency = "EGP",
                Period = new { From = from, To = to },
                SalesOrdersByStatus = salesByStatus,
                SalesOrdersByPaymentStatus = salesByPaymentStatus,
                PurchaseOrdersByStatus = purchasesByStatus
            });
        }

        [HttpGet("monthly-sales")]
        public async Task<IActionResult> GetMonthlySales(
            [FromQuery] DateTime? from,
            [FromQuery] DateTime? to,
            [FromQuery] int? customerId)
        {
            var toExclusive = NormalizeToDate(to);

            var query = _context.SalesOrders
                .AsNoTracking()
                .Where(so => so.Status != "Cancelled");

            if (from.HasValue)
                query = query.Where(so => so.OrderDate >= from.Value);
            if (toExclusive.HasValue)
                query = query.Where(so => so.OrderDate < toExclusive.Value);
            if (customerId.HasValue)
                query = query.Where(so => so.CustomerId == customerId.Value);

            var rawMonths = await query
                .GroupBy(so => new { so.OrderDate.Year, so.OrderDate.Month })
                .Select(g => new
                {
                    g.Key.Year,
                    g.Key.Month,
                    OrdersCount = g.Count(),
                    SubTotal = g.Sum(x => x.SubTotal),
                    DiscountTotal = g.Sum(x => x.DiscountAmount),
                    TaxTotal = g.Sum(x => x.TaxAmount),
                    TotalSales = g.Sum(x => x.TotalAmount),
                    TotalCollected = g.Sum(x => x.PaidAmount)
                })
                .OrderBy(x => x.Year)
                .ThenBy(x => x.Month)
                .ToListAsync();

            var months = rawMonths.Select(m => new
            {
                m.Year,
                m.Month,
                Period = $"{m.Year:D4}-{m.Month:D2}",
                m.OrdersCount,
                m.SubTotal,
                m.DiscountTotal,
                m.TaxTotal,
                m.TotalSales,
                m.TotalCollected,
                AverageOrderValue = m.OrdersCount > 0 ? Math.Round(m.TotalSales / m.OrdersCount, 2) : 0m
            }).ToList();

            return Ok(new
            {
                Currency = "EGP",
                Period = new { From = from, To = to },
                MonthsCount = months.Count,
                Months = months
            });
        }

        [HttpGet("returns")]
        public async Task<IActionResult> GetSalesReturns(
            [FromQuery] DateTime? from,
            [FromQuery] DateTime? to,
            [FromQuery] int? customerId,
            [FromQuery] string? status,
            [FromQuery] int page = 1,
            [FromQuery] int pageSize = 20)
        {
            page = Math.Max(1, page);
            pageSize = Math.Clamp(pageSize, 1, 100);
            var toExclusive = NormalizeToDate(to);

            var query = _context.SalesReturns.AsNoTracking();

            if (from.HasValue)
                query = query.Where(sr => sr.ReturnDate >= from.Value);
            if (toExclusive.HasValue)
                query = query.Where(sr => sr.ReturnDate < toExclusive.Value);
            if (customerId.HasValue)
                query = query.Where(sr => sr.CustomerId == customerId.Value);
            if (!string.IsNullOrWhiteSpace(status))
                query = query.Where(sr => sr.Status == status);

            var summary = await query
                .GroupBy(sr => 1)
                .Select(g => new
                {
                    TotalCount = g.Count(),
                    TotalReturnedUnits = g.Sum(x => x.Quantity),
                    TotalRefundAmount = g.Sum(x => x.RefundAmount)
                })
                .FirstOrDefaultAsync();

            var totalCount = summary?.TotalCount ?? 0;

            var items = await query
                .OrderByDescending(sr => sr.ReturnDate)
                .ThenByDescending(sr => sr.Id)
                .Skip((page - 1) * pageSize)
                .Take(pageSize)
                .Select(sr => new
                {
                    sr.Id,
                    sr.ReturnNumber,
                    sr.ReturnDate,
                    sr.SalesOrderId,
                    SalesOrderNumber = sr.SalesOrder.OrderNumber,
                    sr.CustomerId,
                    CustomerName = sr.Customer.Name,
                    sr.ProductId,
                    ProductSKU = sr.Product.SKU,
                    ProductName = sr.Product.Name,
                    WarehouseName = sr.Warehouse.Name,
                    sr.Quantity,
                    sr.RefundAmount,
                    sr.Reason,
                    sr.Status,
                    sr.Currency
                })
                .ToListAsync();

            return Ok(new
            {
                Currency = "EGP",
                Period = new { From = from, To = to },
                TotalReturnedUnits = summary?.TotalReturnedUnits ?? 0,
                TotalRefundAmount = summary?.TotalRefundAmount ?? 0m,
                TotalCount = totalCount,
                Page = page,
                PageSize = pageSize,
                TotalPages = (int)Math.Ceiling(totalCount / (double)pageSize),
                Items = items
            });
        }

        [HttpGet("unpaid-orders")]
        public async Task<IActionResult> GetUnpaidOrders(
            [FromQuery] DateTime? from,
            [FromQuery] DateTime? to,
            [FromQuery] int? customerId,
            [FromQuery] int? supplierId,
            [FromQuery] string? orderType = "Sales",
            [FromQuery] int page = 1,
            [FromQuery] int pageSize = 20)
        {
            page = Math.Max(1, page);
            pageSize = Math.Clamp(pageSize, 1, 100);
            var toExclusive = NormalizeToDate(to);

            if (string.Equals(orderType, "Purchase", StringComparison.OrdinalIgnoreCase) || (supplierId.HasValue && !customerId.HasValue))
            {
                var poQuery = _context.PurchaseOrders
                    .AsNoTracking()
                    .Where(po => po.Status == "Received" && po.TotalAmount > po.PaidAmount);

                if (from.HasValue) poQuery = poQuery.Where(po => po.OrderDate >= from.Value);
                if (toExclusive.HasValue) poQuery = poQuery.Where(po => po.OrderDate < toExclusive.Value);
                if (supplierId.HasValue) poQuery = poQuery.Where(po => po.SupplierId == supplierId.Value);

                var poSummary = await poQuery
                    .GroupBy(po => 1)
                    .Select(g => new
                    {
                        TotalCount = g.Count(),
                        TotalUnpaidBalance = g.Sum(x => x.TotalAmount - x.PaidAmount)
                    })
                    .FirstOrDefaultAsync();

                var poTotal = poSummary?.TotalCount ?? 0;

                var poItems = await poQuery
                    .OrderByDescending(po => po.TotalAmount - po.PaidAmount)
                    .ThenBy(po => po.OrderDate)
                    .Skip((page - 1) * pageSize)
                    .Take(pageSize)
                    .Select(po => new
                    {
                        OrderType = "PurchaseOrder",
                        po.Id,
                        po.OrderNumber,
                        PartyId = po.SupplierId,
                        PartyName = po.Supplier.Name,
                        po.OrderDate,
                        DueDate = po.ExpectedDate,
                        po.Status,
                        po.PaymentStatus,
                        po.TotalAmount,
                        po.PaidAmount,
                        BalanceDue = po.TotalAmount - po.PaidAmount,
                        po.Currency
                    })
                    .ToListAsync();

                return Ok(new
                {
                    OrderType = "PurchaseOrder",
                    Currency = "EGP",
                    TotalUnpaidBalance = poSummary?.TotalUnpaidBalance ?? 0m,
                    TotalCount = poTotal,
                    Page = page,
                    PageSize = pageSize,
                    TotalPages = (int)Math.Ceiling(poTotal / (double)pageSize),
                    Items = poItems
                });
            }

            var soQuery = _context.SalesOrders
                .AsNoTracking()
                .Where(so => so.Status != "Cancelled" && so.TotalAmount > so.PaidAmount);

            if (from.HasValue) soQuery = soQuery.Where(so => so.OrderDate >= from.Value);
            if (toExclusive.HasValue) soQuery = soQuery.Where(so => so.OrderDate < toExclusive.Value);
            if (customerId.HasValue) soQuery = soQuery.Where(so => so.CustomerId == customerId.Value);

            var soSummary = await soQuery
                .GroupBy(so => 1)
                .Select(g => new
                {
                    TotalCount = g.Count(),
                    TotalUnpaidBalance = g.Sum(x => x.TotalAmount - x.PaidAmount)
                })
                .FirstOrDefaultAsync();

            var totalCount = soSummary?.TotalCount ?? 0;

            var items = await soQuery
                .OrderByDescending(so => so.TotalAmount - so.PaidAmount)
                .ThenBy(so => so.DueDate)
                .Skip((page - 1) * pageSize)
                .Take(pageSize)
                .Select(so => new
                {
                    OrderType = "SalesOrder",
                    so.Id,
                    so.OrderNumber,
                    PartyId = so.CustomerId,
                    PartyName = so.Customer.Name,
                    CustomerCity = so.Customer.City,
                    so.OrderDate,
                    so.DueDate,
                    so.Status,
                    so.PaymentStatus,
                    so.TotalAmount,
                    so.PaidAmount,
                    BalanceDue = so.TotalAmount - so.PaidAmount,
                    so.Currency
                })
                .ToListAsync();

            return Ok(new
            {
                OrderType = "SalesOrder",
                Currency = "EGP",
                TotalUnpaidBalance = soSummary?.TotalUnpaidBalance ?? 0m,
                TotalCount = totalCount,
                Page = page,
                PageSize = pageSize,
                TotalPages = (int)Math.Ceiling(totalCount / (double)pageSize),
                Items = items
            });
        }
    }
}
