using API_System.Data;
using Microsoft.AspNetCore.Mvc;
using Microsoft.EntityFrameworkCore;

namespace API_System.Controllers
{
    [ApiController]
    [Route("api/inventory")]
    public class InventoryController : ControllerBase
    {
        private readonly ApplicationDbContext _context;

        public InventoryController(ApplicationDbContext context)
        {
            _context = context;
        }

        private static DateTime? NormalizeToDate(DateTime? to) =>
            to.HasValue
                ? (to.Value.TimeOfDay == TimeSpan.Zero ? to.Value.Date.AddDays(1) : to.Value.AddTicks(1))
                : null;

        [HttpGet("overview")]
        public async Task<IActionResult> GetOverview([FromQuery] int? warehouseId, [FromQuery] int? categoryId)
        {
            var stockQuery = _context.StockLevels.AsNoTracking();

            if (warehouseId.HasValue)
                stockQuery = stockQuery.Where(sl => sl.WarehouseId == warehouseId.Value);
            if (categoryId.HasValue)
                stockQuery = stockQuery.Where(sl => sl.Product.CategoryId == categoryId.Value);

            var stockSummary = await stockQuery
                .GroupBy(sl => 1)
                .Select(g => new
                {
                    TotalUnitsOnHand = g.Sum(x => x.QuantityOnHand),
                    TotalCostValuation = g.Sum(x => x.QuantityOnHand * x.Product.PurchasePrice),
                    TotalRetailValuation = g.Sum(x => x.QuantityOnHand * x.Product.SellingPrice)
                })
                .FirstOrDefaultAsync();

            var productsQuery = _context.Products.AsNoTracking().Where(p => p.IsActive);
            if (categoryId.HasValue)
                productsQuery = productsQuery.Where(p => p.CategoryId == categoryId.Value);

            var totalProducts = await productsQuery.CountAsync();

            var lowStockCount = await productsQuery
                .Where(p =>
                    (warehouseId.HasValue
                        ? p.StockLevels.Where(sl => sl.WarehouseId == warehouseId.Value).Sum(sl => (int?)sl.QuantityOnHand) ?? 0
                        : p.StockLevels.Sum(sl => (int?)sl.QuantityOnHand) ?? 0) <= p.ReorderLevel)
                .CountAsync();

            var outOfStockCount = await productsQuery
                .Where(p =>
                    (warehouseId.HasValue
                        ? p.StockLevels.Where(sl => sl.WarehouseId == warehouseId.Value).Sum(sl => (int?)sl.QuantityOnHand) ?? 0
                        : p.StockLevels.Sum(sl => (int?)sl.QuantityOnHand) ?? 0) == 0)
                .CountAsync();

            var categoriesCount = await _context.Categories.AsNoTracking().CountAsync();
            var warehousesCount = await _context.Warehouses.AsNoTracking().CountAsync(w => w.IsActive);

            var totalCost = stockSummary?.TotalCostValuation ?? 0m;
            var totalRetail = stockSummary?.TotalRetailValuation ?? 0m;

            return Ok(new
            {
                Company = "Alpha Trading Company",
                Currency = "EGP",
                Filters = new { WarehouseId = warehouseId, CategoryId = categoryId },
                TotalActiveProducts = totalProducts,
                CategoriesCount = categoriesCount,
                ActiveWarehousesCount = warehousesCount,
                TotalUnitsOnHand = stockSummary?.TotalUnitsOnHand ?? 0,
                TotalCostValuation = totalCost,
                TotalRetailValuation = totalRetail,
                PotentialGrossProfit = totalRetail - totalCost,
                LowStockProductsCount = lowStockCount,
                OutOfStockProductsCount = outOfStockCount
            });
        }

        [HttpGet("products")]
        public async Task<IActionResult> GetProducts(
            [FromQuery] int? categoryId,
            [FromQuery] int? warehouseId,
            [FromQuery] string? search,
            [FromQuery] bool? isActive,
            [FromQuery] int page = 1,
            [FromQuery] int pageSize = 20)
        {
            page = Math.Max(1, page);
            pageSize = Math.Clamp(pageSize, 1, 100);

            var query = _context.Products.AsNoTracking();

            if (categoryId.HasValue)
                query = query.Where(p => p.CategoryId == categoryId.Value);
            if (isActive.HasValue)
                query = query.Where(p => p.IsActive == isActive.Value);
            if (!string.IsNullOrWhiteSpace(search))
                query = query.Where(p => p.Name.Contains(search) || p.SKU.Contains(search));

            var totalCount = await query.CountAsync();

            var items = await query
                .OrderBy(p => p.SKU)
                .Skip((page - 1) * pageSize)
                .Take(pageSize)
                .Select(p => new
                {
                    p.Id,
                    p.SKU,
                    p.Name,
                    p.CategoryId,
                    CategoryName = p.Category.Name,
                    p.Unit,
                    p.PurchasePrice,
                    p.SellingPrice,
                    p.ReorderLevel,
                    p.Currency,
                    p.IsActive,
                    TotalStock = warehouseId.HasValue
                        ? p.StockLevels.Where(sl => sl.WarehouseId == warehouseId.Value).Sum(sl => (int?)sl.QuantityOnHand) ?? 0
                        : p.StockLevels.Sum(sl => (int?)sl.QuantityOnHand) ?? 0
                })
                .ToListAsync();

            var result = items.Select(p => new
            {
                p.Id,
                p.SKU,
                p.Name,
                p.CategoryId,
                p.CategoryName,
                p.Unit,
                p.PurchasePrice,
                p.SellingPrice,
                p.ReorderLevel,
                p.TotalStock,
                StockCostValue = p.TotalStock * p.PurchasePrice,
                IsLowStock = p.TotalStock <= p.ReorderLevel,
                p.Currency,
                p.IsActive
            });

            return Ok(new
            {
                TotalCount = totalCount,
                Page = page,
                PageSize = pageSize,
                TotalPages = (int)Math.Ceiling(totalCount / (double)pageSize),
                Items = result
            });
        }

        [HttpGet("products/{id:int}")]
        public async Task<IActionResult> GetProductById(int id)
        {
            var product = await _context.Products
                .AsNoTracking()
                .Where(p => p.Id == id)
                .Select(p => new
                {
                    p.Id,
                    p.SKU,
                    p.Name,
                    p.CategoryId,
                    CategoryName = p.Category.Name,
                    p.Unit,
                    p.PurchasePrice,
                    p.SellingPrice,
                    p.ReorderLevel,
                    p.Currency,
                    p.IsActive,
                    p.CreatedAt,
                    StockByWarehouse = p.StockLevels
                        .OrderBy(sl => sl.Warehouse.Code)
                        .Select(sl => new
                        {
                            sl.WarehouseId,
                            WarehouseCode = sl.Warehouse.Code,
                            WarehouseName = sl.Warehouse.Name,
                            sl.QuantityOnHand,
                            CostValue = sl.QuantityOnHand * p.PurchasePrice,
                            sl.LastUpdated
                        })
                        .ToList(),
                    TotalUnitsSold = p.SalesOrderItems
                        .Where(i => i.SalesOrder.Status != "Cancelled")
                        .Sum(i => (int?)i.Quantity) ?? 0,
                    TotalRevenueGenerated = p.SalesOrderItems
                        .Where(i => i.SalesOrder.Status != "Cancelled")
                        .Sum(i => (decimal?)i.LineTotal) ?? 0m
                })
                .FirstOrDefaultAsync();

            if (product == null)
                return NotFound(new { Message = $"Product {id} not found." });

            var totalStock = product.StockByWarehouse.Sum(w => w.QuantityOnHand);

            return Ok(new
            {
                product.Id,
                product.SKU,
                product.Name,
                product.CategoryId,
                product.CategoryName,
                product.Unit,
                product.PurchasePrice,
                product.SellingPrice,
                GrossMarginPerUnit = product.SellingPrice - product.PurchasePrice,
                product.ReorderLevel,
                TotalStock = totalStock,
                IsLowStock = totalStock <= product.ReorderLevel,
                TotalCostValuation = totalStock * product.PurchasePrice,
                TotalRetailValuation = totalStock * product.SellingPrice,
                product.Currency,
                product.IsActive,
                product.CreatedAt,
                product.TotalUnitsSold,
                product.TotalRevenueGenerated,
                product.StockByWarehouse
            });
        }

        [HttpGet("categories")]
        public async Task<IActionResult> GetCategories()
        {
            var categories = await _context.Categories
                .AsNoTracking()
                .OrderBy(c => c.Name)
                .Select(c => new
                {
                    c.Id,
                    c.Name,
                    c.Description,
                    ProductsCount = c.Products.Count,
                    TotalUnitsOnHand = c.Products
                        .SelectMany(p => p.StockLevels)
                        .Sum(sl => (int?)sl.QuantityOnHand) ?? 0,
                    TotalCostValuation = c.Products
                        .SelectMany(p => p.StockLevels)
                        .Sum(sl => (decimal?)(sl.QuantityOnHand * sl.Product.PurchasePrice)) ?? 0m,
                    Currency = "EGP"
                })
                .ToListAsync();

            return Ok(categories);
        }

        [HttpGet("warehouses")]
        public async Task<IActionResult> GetWarehouses()
        {
            var warehouses = await _context.Warehouses
                .AsNoTracking()
                .OrderBy(w => w.Code)
                .Select(w => new
                {
                    w.Id,
                    w.Code,
                    w.Name,
                    w.Location,
                    w.ManagerName,
                    w.IsActive,
                    TrackedProductsCount = w.StockLevels.Count(sl => sl.QuantityOnHand > 0),
                    TotalUnitsOnHand = w.StockLevels.Sum(sl => (int?)sl.QuantityOnHand) ?? 0,
                    TotalCostValuation = w.StockLevels.Sum(sl => (decimal?)(sl.QuantityOnHand * sl.Product.PurchasePrice)) ?? 0m,
                    TotalRetailValuation = w.StockLevels.Sum(sl => (decimal?)(sl.QuantityOnHand * sl.Product.SellingPrice)) ?? 0m,
                    Currency = "EGP"
                })
                .ToListAsync();

            return Ok(warehouses);
        }

        [HttpGet("stock-levels")]
        public async Task<IActionResult> GetStockLevels(
            [FromQuery] int? productId,
            [FromQuery] int? categoryId,
            [FromQuery] int? warehouseId,
            [FromQuery] bool? lowStockOnly,
            [FromQuery] int page = 1,
            [FromQuery] int pageSize = 30)
        {
            page = Math.Max(1, page);
            pageSize = Math.Clamp(pageSize, 1, 100);

            var query = _context.StockLevels.AsNoTracking();

            if (productId.HasValue)
                query = query.Where(sl => sl.ProductId == productId.Value);
            if (categoryId.HasValue)
                query = query.Where(sl => sl.Product.CategoryId == categoryId.Value);
            if (warehouseId.HasValue)
                query = query.Where(sl => sl.WarehouseId == warehouseId.Value);
            if (lowStockOnly == true)
                query = query.Where(sl => sl.QuantityOnHand <= sl.Product.ReorderLevel);

            var totalCount = await query.CountAsync();

            var items = await query
                .OrderBy(sl => sl.Product.SKU)
                .ThenBy(sl => sl.Warehouse.Code)
                .Skip((page - 1) * pageSize)
                .Take(pageSize)
                .Select(sl => new
                {
                    sl.Id,
                    sl.ProductId,
                    SKU = sl.Product.SKU,
                    ProductName = sl.Product.Name,
                    CategoryName = sl.Product.Category.Name,
                    sl.WarehouseId,
                    WarehouseCode = sl.Warehouse.Code,
                    WarehouseName = sl.Warehouse.Name,
                    sl.QuantityOnHand,
                    sl.Product.ReorderLevel,
                    sl.Product.PurchasePrice,
                    CostValue = sl.QuantityOnHand * sl.Product.PurchasePrice,
                    sl.LastUpdated,
                    Currency = "EGP"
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

        [HttpGet("stock-movements")]
        public async Task<IActionResult> GetStockMovements(
            [FromQuery] int? productId,
            [FromQuery] int? warehouseId,
            [FromQuery] string? movementType,
            [FromQuery] DateTime? from,
            [FromQuery] DateTime? to,
            [FromQuery] int page = 1,
            [FromQuery] int pageSize = 30)
        {
            page = Math.Max(1, page);
            pageSize = Math.Clamp(pageSize, 1, 100);
            var toExclusive = NormalizeToDate(to);

            var query = _context.StockMovements.AsNoTracking();

            if (productId.HasValue)
                query = query.Where(sm => sm.ProductId == productId.Value);
            if (warehouseId.HasValue)
                query = query.Where(sm => sm.WarehouseId == warehouseId.Value);
            if (!string.IsNullOrWhiteSpace(movementType))
                query = query.Where(sm => sm.MovementType == movementType);
            if (from.HasValue)
                query = query.Where(sm => sm.MovementDate >= from.Value);
            if (toExclusive.HasValue)
                query = query.Where(sm => sm.MovementDate < toExclusive.Value);

            var totalCount = await query.CountAsync();

            var items = await query
                .OrderByDescending(sm => sm.MovementDate)
                .ThenByDescending(sm => sm.Id)
                .Skip((page - 1) * pageSize)
                .Take(pageSize)
                .Select(sm => new
                {
                    sm.Id,
                    sm.ProductId,
                    SKU = sm.Product.SKU,
                    ProductName = sm.Product.Name,
                    sm.WarehouseId,
                    WarehouseCode = sm.Warehouse.Code,
                    WarehouseName = sm.Warehouse.Name,
                    sm.MovementType,
                    sm.QuantityChange,
                    sm.ReferenceType,
                    sm.ReferenceId,
                    sm.MovementDate,
                    sm.Notes
                })
                .ToListAsync();

            return Ok(new
            {
                Period = new { From = from, To = to },
                TotalCount = totalCount,
                Page = page,
                PageSize = pageSize,
                TotalPages = (int)Math.Ceiling(totalCount / (double)pageSize),
                Items = items
            });
        }

        [HttpGet("low-stock")]
        public async Task<IActionResult> GetLowStock(
            [FromQuery] int? warehouseId,
            [FromQuery] int? categoryId,
            [FromQuery] int page = 1,
            [FromQuery] int pageSize = 20)
        {
            page = Math.Max(1, page);
            pageSize = Math.Clamp(pageSize, 1, 100);

            var query = _context.Products
                .AsNoTracking()
                .Where(p => p.IsActive);

            if (categoryId.HasValue)
                query = query.Where(p => p.CategoryId == categoryId.Value);

            var projected = query.Select(p => new
            {
                p.Id,
                p.SKU,
                p.Name,
                p.CategoryId,
                CategoryName = p.Category.Name,
                p.Unit,
                p.PurchasePrice,
                p.SellingPrice,
                p.ReorderLevel,
                QuantityOnHand = warehouseId.HasValue
                    ? p.StockLevels.Where(sl => sl.WarehouseId == warehouseId.Value).Sum(sl => (int?)sl.QuantityOnHand) ?? 0
                    : p.StockLevels.Sum(sl => (int?)sl.QuantityOnHand) ?? 0
            })
            .Where(x => x.QuantityOnHand <= x.ReorderLevel);

            var totalCount = await projected.CountAsync();

            var items = await projected
                .OrderBy(x => x.QuantityOnHand - x.ReorderLevel)
                .ThenBy(x => x.SKU)
                .Skip((page - 1) * pageSize)
                .Take(pageSize)
                .ToListAsync();

            var result = items.Select(x => new
            {
                x.Id,
                x.SKU,
                x.Name,
                x.CategoryId,
                x.CategoryName,
                x.Unit,
                x.QuantityOnHand,
                x.ReorderLevel,
                Shortage = Math.Max(0, x.ReorderLevel - x.QuantityOnHand),
                EstimatedRestockCost = Math.Max(1, x.ReorderLevel * 2 - x.QuantityOnHand) * x.PurchasePrice,
                Currency = "EGP"
            });

            return Ok(new
            {
                Filters = new { WarehouseId = warehouseId, CategoryId = categoryId },
                TotalCount = totalCount,
                Page = page,
                PageSize = pageSize,
                TotalPages = (int)Math.Ceiling(totalCount / (double)pageSize),
                Items = result
            });
        }

        [HttpGet("valuation")]
        public async Task<IActionResult> GetValuation([FromQuery] int? warehouseId, [FromQuery] int? categoryId)
        {
            var stockQuery = _context.StockLevels.AsNoTracking();

            if (warehouseId.HasValue)
                stockQuery = stockQuery.Where(sl => sl.WarehouseId == warehouseId.Value);
            if (categoryId.HasValue)
                stockQuery = stockQuery.Where(sl => sl.Product.CategoryId == categoryId.Value);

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

            var totalCost = byWarehouse.Sum(w => w.CostValuation);
            var totalRetail = byWarehouse.Sum(w => w.RetailValuation);

            return Ok(new
            {
                Currency = "EGP",
                Filters = new { WarehouseId = warehouseId, CategoryId = categoryId },
                TotalUnitsOnHand = byWarehouse.Sum(w => w.TotalUnits),
                TotalCostValuation = totalCost,
                TotalRetailValuation = totalRetail,
                PotentialMargin = totalRetail - totalCost,
                ByWarehouse = byWarehouse,
                ByCategory = byCategory
            });
        }

        [HttpGet("top-selling-products")]
        public async Task<IActionResult> GetTopSellingProducts(
            [FromQuery] DateTime? from,
            [FromQuery] DateTime? to,
            [FromQuery] int? categoryId,
            [FromQuery] int limit = 10)
        {
            limit = Math.Clamp(limit, 1, 50);
            var toExclusive = NormalizeToDate(to);

            var query = _context.SalesOrderItems
                .AsNoTracking()
                .Where(i => i.SalesOrder.Status != "Cancelled");

            if (from.HasValue)
                query = query.Where(i => i.SalesOrder.OrderDate >= from.Value);
            if (toExclusive.HasValue)
                query = query.Where(i => i.SalesOrder.OrderDate < toExclusive.Value);
            if (categoryId.HasValue)
                query = query.Where(i => i.Product.CategoryId == categoryId.Value);

            var topProducts = await query
                .GroupBy(i => new
                {
                    i.ProductId,
                    i.Product.SKU,
                    i.Product.Name,
                    CategoryName = i.Product.Category.Name,
                    i.Product.SellingPrice,
                    i.Product.PurchasePrice
                })
                .Select(g => new
                {
                    g.Key.ProductId,
                    g.Key.SKU,
                    g.Key.Name,
                    g.Key.CategoryName,
                    UnitsSold = g.Sum(x => x.Quantity),
                    OrdersCount = g.Select(x => x.SalesOrderId).Distinct().Count(),
                    TotalRevenue = g.Sum(x => x.LineTotal),
                    TotalCost = g.Sum(x => x.Quantity * x.UnitCost),
                    GrossProfit = g.Sum(x => x.LineTotal - (x.Quantity * x.UnitCost)),
                    Currency = "EGP"
                })
                .OrderByDescending(x => x.UnitsSold)
                .ThenByDescending(x => x.TotalRevenue)
                .Take(limit)
                .ToListAsync();

            return Ok(new
            {
                Currency = "EGP",
                Period = new { From = from, To = to },
                Limit = limit,
                Items = topProducts
            });
        }

        [HttpGet("slow-moving-products")]
        public async Task<IActionResult> GetSlowMovingProducts(
            [FromQuery] DateTime? from,
            [FromQuery] DateTime? to,
            [FromQuery] int? categoryId,
            [FromQuery] int limit = 10)
        {
            limit = Math.Clamp(limit, 1, 50);
            var effectiveFrom = from ?? new DateTime(2026, 9, 1); // Default to last ~90 days for slow-mover detection
            var toExclusive = NormalizeToDate(to);

            var productsQuery = _context.Products
                .AsNoTracking()
                .Where(p => p.IsActive);

            if (categoryId.HasValue)
                productsQuery = productsQuery.Where(p => p.CategoryId == categoryId.Value);

            var rows = await productsQuery
                .Select(p => new
                {
                    p.Id,
                    p.SKU,
                    p.Name,
                    CategoryName = p.Category.Name,
                    p.PurchasePrice,
                    p.SellingPrice,
                    CurrentStock = p.StockLevels.Sum(sl => (int?)sl.QuantityOnHand) ?? 0,
                    UnitsSoldInPeriod = p.SalesOrderItems
                        .Where(i => i.SalesOrder.Status != "Cancelled" &&
                                    i.SalesOrder.OrderDate >= effectiveFrom &&
                                    (!toExclusive.HasValue || i.SalesOrder.OrderDate < toExclusive.Value))
                        .Sum(i => (int?)i.Quantity) ?? 0,
                    LastSoldDate = p.SalesOrderItems
                        .Where(i => i.SalesOrder.Status != "Cancelled")
                        .Max(i => (DateTime?)i.SalesOrder.OrderDate)
                })
                .OrderBy(x => x.UnitsSoldInPeriod)
                .ThenByDescending(x => x.CurrentStock * x.PurchasePrice)
                .Take(limit)
                .ToListAsync();

            var result = rows.Select(x => new
            {
                x.Id,
                x.SKU,
                x.Name,
                x.CategoryName,
                x.CurrentStock,
                StockCostValue = x.CurrentStock * x.PurchasePrice,
                x.UnitsSoldInPeriod,
                x.LastSoldDate,
                Currency = "EGP"
            });

            return Ok(new
            {
                Currency = "EGP",
                Period = new { From = effectiveFrom, To = to },
                Limit = limit,
                Items = result
            });
        }
    }
}
