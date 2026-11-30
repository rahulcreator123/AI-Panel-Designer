from enum import Enum
from typing import Optional
from pydantic import BaseModel, Field, ConfigDict, model_validator


class PanelCategory(str, Enum):
    EB_METERING = "eb_metering"
    LT_PCC = "lt_pcc"
    MCC = "mcc"
    MDB = "mdb"
    SMDB = "smdb"
    DB = "db"
    APFC = "apfc"
    PLC = "plc"
    VFD = "vfd"
    SOLAR_ACDB = "solar_acdb"
    SOLAR_DCDB = "solar_dcdb"
    CUSTOM = "custom"


class DesignStatus(str, Enum):
    DRAFT = "draft"
    NEEDS_INFORMATION = "needs_information"
    STRUCTURALLY_VALID = "structurally_valid"
    ENGINEERING_REVIEW_REQUIRED = "engineering_review_required"
    APPROVED_BY_ENGINEER = "approved_by_engineer"


class TerminalKind(str, Enum):
    POWER = "power"
    CONTROL = "control"
    EARTH = "earth"
    NEUTRAL = "neutral"
    AUXILIARY = "auxiliary"
    COMMUNICATION = "communication"


class Component(BaseModel):
    model_config = ConfigDict(extra="forbid")

    component_id: str = Field(min_length=1)
    tag: str = Field(min_length=1, description="Drawing tag, for example QF1 or KM1")
    description: str
    category: str
    manufacturer: Optional[str] = None
    part_number: Optional[str] = None
    rated_voltage_v: Optional[float] = Field(default=None, gt=0)
    rated_current_a: Optional[float] = Field(default=None, gt=0)
    breaking_capacity_ka: Optional[float] = Field(default=None, gt=0)
    quantity: int = Field(default=1, ge=1)
    datasheet_reference: Optional[str] = None
    verified_data: bool = False


class Terminal(BaseModel):
    model_config = ConfigDict(extra="forbid")

    terminal_id: str = Field(min_length=1)
    component_id: str = Field(min_length=1)
    terminal_name: str = Field(min_length=1, description="For example L1, T1, A1, A2, 13, 14")
    kind: TerminalKind
    description: Optional[str] = None
    required_connection: bool = False
    max_connections: Optional[int] = Field(default=None, ge=1)


class ElectricalConnection(BaseModel):
    model_config = ConfigDict(extra="forbid")

    connection_id: str = Field(min_length=1)
    from_terminal_id: str = Field(min_length=1)
    to_terminal_id: str = Field(min_length=1)
    wire_number: Optional[str] = None
    conductor_type: Optional[str] = None
    cross_section_mm2: Optional[float] = Field(default=None, gt=0)
    wire_color: Optional[str] = None
    reference: Optional[str] = None


class Enclosure(BaseModel):
    model_config = ConfigDict(extra="forbid")

    width_mm: Optional[float] = Field(default=None, gt=0)
    height_mm: Optional[float] = Field(default=None, gt=0)
    depth_mm: Optional[float] = Field(default=None, gt=0)
    ip_rating: Optional[str] = None
    mounting_type: Optional[str] = None
    material: Optional[str] = None


class PanelSpecification(BaseModel):
    model_config = ConfigDict(extra="forbid")

    project_name: str = Field(min_length=1)
    panel_name: str = Field(min_length=1)
    category: PanelCategory
    system_voltage_v: Optional[float] = Field(default=None, gt=0)
    phase_count: Optional[int] = Field(default=None, ge=1, le=3)
    frequency_hz: Optional[float] = Field(default=None, gt=0)
    fault_level_ka: Optional[float] = Field(default=None, gt=0)
    incoming_supply_description: Optional[str] = None
    earthing_system: Optional[str] = None
    enclosure: Enclosure = Field(default_factory=Enclosure)
    design_notes: list[str] = Field(default_factory=list)


class PanelDesign(BaseModel):
    model_config = ConfigDict(extra="forbid")

    design_id: str = Field(min_length=1)
    specification: PanelSpecification
    components: list[Component] = Field(default_factory=list)
    terminals: list[Terminal] = Field(default_factory=list)
    connections: list[ElectricalConnection] = Field(default_factory=list)
    status: DesignStatus = DesignStatus.DRAFT

    @model_validator(mode="after")
    def validate_structure(self):
        component_ids = [item.component_id for item in self.components]
        terminal_ids = [item.terminal_id for item in self.terminals]
        connection_ids = [item.connection_id for item in self.connections]

        if len(component_ids) != len(set(component_ids)):
            raise ValueError("Duplicate component_id found")

        if len(terminal_ids) != len(set(terminal_ids)):
            raise ValueError("Duplicate terminal_id found")

        if len(connection_ids) != len(set(connection_ids)):
            raise ValueError("Duplicate connection_id found")

        component_id_set = set(component_ids)
        terminal_id_set = set(terminal_ids)

        for terminal in self.terminals:
            if terminal.component_id not in component_id_set:
                raise ValueError(
                    f"Terminal {terminal.terminal_id} refers to missing "
                    f"component {terminal.component_id}"
                )

        seen_connections = set()

        for connection in self.connections:
            if connection.from_terminal_id not in terminal_id_set:
                raise ValueError(
                    f"Connection {connection.connection_id} has missing "
                    f"source terminal {connection.from_terminal_id}"
                )

            if connection.to_terminal_id not in terminal_id_set:
                raise ValueError(
                    f"Connection {connection.connection_id} has missing "
                    f"destination terminal {connection.to_terminal_id}"
                )

            if connection.from_terminal_id == connection.to_terminal_id:
                raise ValueError(
                    f"Connection {connection.connection_id} connects a terminal to itself"
                )

            pair = (
                connection.from_terminal_id,
                connection.to_terminal_id
            )
            reverse_pair = (
                connection.to_terminal_id,
                connection.from_terminal_id
            )

            if pair in seen_connections or reverse_pair in seen_connections:
                raise ValueError(
                    f"Duplicate connection detected between "
                    f"{connection.from_terminal_id} and {connection.to_terminal_id}"
                )

            seen_connections.add(pair)

        return self
