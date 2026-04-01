"""Tests for the C# Tree-sitter parser."""

from app.services.parser import CSharpParser


class TestCSharpParser:
    def setup_method(self) -> None:
        self.parser = CSharpParser()

    def test_parse_simple_class(self) -> None:
        source = """
using System;

namespace ApexOS.Controllers
{
    public class ClientsController : Controller
    {
        public IActionResult Index()
        {
            return View();
        }
    }
}
"""
        classes = self.parser.parse_source(source)
        assert len(classes) == 1
        cls = classes[0]
        assert cls.name == "ClientsController"
        assert cls.namespace == "ApexOS.Controllers"
        assert "Controller" in cls.base_classes
        assert len(cls.methods) == 1
        assert cls.methods[0].name == "Index"

    def test_parse_interface_implementation(self) -> None:
        source = """
namespace ApexOS.Services
{
    public class InvoiceService : IInvoiceService, IDisposable
    {
        public decimal CalculateVAT(decimal amount)
        {
            return amount * 0.23m;
        }

        public void Dispose()
        {
        }
    }
}
"""
        classes = self.parser.parse_source(source)
        assert len(classes) == 1
        cls = classes[0]
        assert cls.name == "InvoiceService"
        assert "IInvoiceService" in cls.interfaces
        assert "IDisposable" in cls.interfaces
        assert len(cls.methods) == 2

    def test_parse_constructor_injection(self) -> None:
        source = """
namespace ApexOS.Controllers
{
    public class ProposalsController : Controller
    {
        private readonly ApplicationDbContext _context;
        private readonly IMediator _mediator;

        public ProposalsController(ApplicationDbContext context, IMediator mediator)
        {
            _context = context;
            _mediator = mediator;
        }
    }
}
"""
        classes = self.parser.parse_source(source)
        assert len(classes) == 1
        cls = classes[0]
        assert "ApplicationDbContext" in cls.injected_services
        assert "IMediator" in cls.injected_services

    def test_parse_empty_source(self) -> None:
        classes = self.parser.parse_source("")
        assert classes == []

    def test_parse_multiple_classes(self) -> None:
        source = """
namespace ApexOS.Models
{
    public class Client
    {
        public int Id { get; set; }
        public string Name { get; set; }
    }

    public class Invoice
    {
        public int Id { get; set; }
        public decimal Amount { get; set; }
    }
}
"""
        classes = self.parser.parse_source(source)
        assert len(classes) == 2
        names = [c.name for c in classes]
        assert "Client" in names
        assert "Invoice" in names

    def test_parse_method_parameters(self) -> None:
        source = """
namespace Test
{
    public class Calculator
    {
        public decimal Calculate(decimal amount, int quantity)
        {
            return amount * quantity;
        }
    }
}
"""
        classes = self.parser.parse_source(source)
        assert len(classes) == 1
        method = classes[0].methods[0]
        assert method.name == "Calculate"
        assert method.return_type == "decimal"
        assert len(method.parameters) == 2
        assert method.parameters[0]["name"] == "amount"
        assert method.parameters[1]["name"] == "quantity"
