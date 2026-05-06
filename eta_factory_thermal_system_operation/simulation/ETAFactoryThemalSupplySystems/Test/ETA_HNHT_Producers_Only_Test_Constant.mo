within ETAFactoryThemalSupplySystems.Test;
model ETA_HNHT_Producers_Only_Test_Constant
  extends ThermalSystemsControlLib.BaseClasses.Icons.Test_Icon;
  Modelica.Blocks.Sources.Sine ambient_temperature(
    amplitude=15,
    f=1/(24*60*60),
    offset=10) annotation (Placement(transformation(extent={{-40,2},{-20,22}})));
  ETA_HNHT_Producers_Only eTA_HNHT_Producers_Only(
    BufferStorage_T_start_upper=330.15,
    CondensingBoilerSystem_dp_nominal(displayUnit="bar"),
    VSIStorageSystem_dp_nominal(displayUnit="bar") = 50000,
    redeclare package Medium = ThermalSystemsControlLib.BaseClasses.Media.Water,
    use_PressureLoss=true) annotation (Placement(transformation(
        extent={{-10,-10},{10,10}},
        rotation=270,
        origin={70,8})));
  Modelica.Blocks.Sources.RealExpression realExpression(y=1) annotation (Placement(transformation(extent={{40,34},{60,54}})));
  Modelica.Blocks.Sources.RealExpression realExpression1(y=0) annotation (Placement(transformation(extent={{46,52},{66,72}})));
  Modelica.Blocks.Sources.RealExpression realExpression2(y=0) annotation (Placement(transformation(extent={{-40,-30},{-20,-10}})));
equation
  connect(eTA_HNHT_Producers_Only.T_ambient, ambient_temperature.y) annotation (Line(points={{58,10},{-16,10},{-16,12},{-19,12}},              color={0,0,127}));
  connect(realExpression1.y, eTA_HNHT_Producers_Only.bProductionModeActivated) annotation (Line(points={{67,62},{78,62},{78,20}}, color={0,0,127}));
  connect(realExpression.y, eTA_HNHT_Producers_Only.bHeatingModeActivated) annotation (Line(points={{61,44},{72,44},{72,20}}, color={0,0,127}));
  connect(realExpression2.y, eTA_HNHT_Producers_Only.fVolumeFlow_HeatExchanger1) annotation (Line(points={{-19,-20},{50,-20},{50,-6},{58,-6}}, color={0,0,127}));
  connect(realExpression2.y, eTA_HNHT_Producers_Only.fHeatFlowRate_HeatExchanger1) annotation (Line(points={{-19,-20},{50,-20},{50,-2},{58,-2}}, color={0,0,127}));
  connect(realExpression2.y, eTA_HNHT_Producers_Only.fVolumeFlow_CentralMachineHeating) annotation (Line(points={{-19,-20},{50,-20},{50,2},{58,2}}, color={0,0,127}));
  connect(realExpression2.y, eTA_HNHT_Producers_Only.fHeatFlowRate_CentralMachineHeating) annotation (Line(points={{-19,-20},{50,-20},{50,6},{58,6}}, color={0,0,127}));
  connect(realExpression2.y, eTA_HNHT_Producers_Only.fVolumeFlow_StaticHeating) annotation (Line(points={{-19,-20},{50,-20},{50,14},{58,14}}, color={0,0,127}));
  connect(realExpression2.y, eTA_HNHT_Producers_Only.fHeatFlowRate_StaticHeating) annotation (Line(points={{-19,-20},{50,-20},{50,18},{58,18}}, color={0,0,127}));
  annotation (experiment(StopTime=86400, __Dymola_Algorithm="Cvode"));
end ETA_HNHT_Producers_Only_Test_Constant;
