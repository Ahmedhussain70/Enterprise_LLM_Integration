using System.ComponentModel.DataAnnotations;

namespace API_System.Models
{
    public class Warehouse
    {
        public int Id { get; set; }

        [Required, MaxLength(20)]
        public string Code { get; set; } = string.Empty;

        [Required, MaxLength(150)]
        public string Name { get; set; } = string.Empty;

        [Required, MaxLength(200)]
        public string Location { get; set; } = string.Empty;

        [MaxLength(100)]
        public string? ManagerName { get; set; }

        public bool IsActive { get; set; } = true;

        public ICollection<StockLevel> StockLevels { get; set; } = new List<StockLevel>();
        public ICollection<StockMovement> StockMovements { get; set; } = new List<StockMovement>();
    }
}
